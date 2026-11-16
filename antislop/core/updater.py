from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Default community ruleset feeds — also loaded dynamically from feeds.json
# These are fallback defaults only; feeds.json is the authoritative source.
DEFAULT_FEEDS: Dict[str, str] = {
    "gptslop_core": "https://raw.githubusercontent.com/AlpinDale/gptslop/main/gptslop.json",
}


def _load_feeds_from_registry(rulesets_dir: Path) -> Dict[str, str]:
    """
    Read feeds.json from the rulesets directory and extract machine-downloadable feeds.
    Only feeds with a direct JSON source_url (ending in .json) are eligible for auto-update.
    Non-JSON sources (Wikipedia article pages, Nature journals) are informational only.
    """
    feeds_file = rulesets_dir / "feeds.json"
    if not feeds_file.exists():
        return {}
    try:
        data = json.loads(feeds_file.read_text(encoding="utf-8"))
        result: Dict[str, str] = {}
        for feed in data.get("feeds", []):
            feed_id = feed.get("id", "")
            url = feed.get("source_url", "")
            if feed_id and url and url.endswith(".json"):
                result[feed_id] = url
        return result
    except Exception:
        return {}


class RuleUpdater:
    """
    Dynamic Ruleset Sync Engine.
    Periodically fetches and syncs the latest AI slop patterns, buzzwords,
    and agent delimiters from remote community feeds.

    Feed sources are read from feeds.json (authoritative registry) and merged
    with DEFAULT_FEEDS as a fallback. Only URLs returning valid AntiSlop JSON
    (with an 'entries' array) are written to disk.

    Offline-first: If network fails or times out, seamlessly falls back
    to local rules without blocking the user.

    Vale auto-sync: When any ruleset is updated, Vale styles are automatically
    re-exported to .vale/styles/AntiSlop/ if that directory already exists.
    """

    def __init__(self, rulesets_dir: Optional[Path] = None, interval_hours: float = 24.0):
        self.rulesets_dir = rulesets_dir or (Path(__file__).resolve().parent.parent / "rulesets")
        self.interval_seconds = interval_hours * 3600.0
        self.stamp_file = self.rulesets_dir / ".last_updated"

    def get_last_updated(self) -> Optional[float]:
        if self.stamp_file.exists():
            try:
                return float(self.stamp_file.read_text(encoding="utf-8").strip())
            except Exception:
                return None
        return None

    def should_auto_update(self) -> bool:
        last = self.get_last_updated()
        if last is None:
            return True
        return (time.time() - last) > self.interval_seconds

    def _resolve_feeds(self, override: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Resolve feeds: use explicit override if provided; otherwise merge registry + defaults."""
        if override is not None:
            return override
        merged: Dict[str, str] = {}
        merged.update(DEFAULT_FEEDS)
        merged.update(_load_feeds_from_registry(self.rulesets_dir))
        return merged

    def check_and_update(self, feeds: Optional[Dict[str, str]] = None, timeout: float = 3.0) -> List[str]:
        """
        Runs an auto-update check only if the update interval has elapsed.
        """
        if not self.should_auto_update():
            return []
        return self.force_update(feeds=feeds, timeout=timeout)

    def force_update(self, feeds: Optional[Dict[str, str]] = None, timeout: float = 3.0) -> List[str]:
        """
        Forces an immediate update from all registered feeds.
        Returns a list of status messages for each feed.
        After any successful update, re-exports Vale styles if the .vale directory exists.
        """
        active_feeds = self._resolve_feeds(override=feeds)
        logs: List[str] = []
        updated_any = False

        for name, url in active_feeds.items():
            success, msg = self._fetch_and_save_feed(name, url, timeout=timeout)
            logs.append(msg)
            if success:
                updated_any = True

        # Update timestamp file
        try:
            self.stamp_file.write_text(str(time.time()), encoding="utf-8")
        except Exception:
            pass

        # Vale auto-sync: re-export styles if .vale/styles/AntiSlop/ already exists
        if updated_any:
            vale_log = self._vale_auto_sync()
            if vale_log:
                logs.append(vale_log)

        return logs

    def _vale_auto_sync(self) -> str:
        """
        Re-exports Vale styles automatically after a successful ruleset update.
        Only runs if the .vale/styles/AntiSlop directory already exists
        (meaning the user previously ran --export-vale, so they want it kept in sync).
        """
        try:
            # Look for .vale/styles/AntiSlop relative to the project root
            project_root = self.rulesets_dir.parent.parent
            vale_antislop = project_root / ".vale" / "styles" / "AntiSlop"
            if not vale_antislop.exists():
                return ""

            from antislop.adapters.vale_exporter import ValeExporter
            exporter = ValeExporter(rulesets_dir=self.rulesets_dir)
            exporter.export(vale_antislop.parent)
            return f"✓ Vale styles auto-synced → {vale_antislop}"
        except Exception as e:
            return f"⚠ Vale auto-sync skipped: {e}"

    def _fetch_and_save_feed(self, name: str, url: str, timeout: float = 3.0) -> Tuple[bool, str]:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AntiSlop-RuleUpdater/1.0 (+https://github.com/antislop/antislop)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status != 200:
                    return False, f"⚠ {name}: HTTP {response.status} from {url}"
                content = response.read().decode("utf-8")

                # Validate JSON structure
                data = json.loads(content)
                if not isinstance(data, dict) or "entries" not in data:
                    return False, f"⚠ {name}: Remote JSON missing 'entries' array"

                target_file = self.rulesets_dir / f"{name}.json"
                target_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                entry_count = len(data.get("entries", []))
                return True, f"✓ {name}: Updated ({entry_count} patterns from {url})"
        except urllib.error.URLError as e:
            # Offline or DNS resolution failed: gracefully report offline status
            return False, f"ℹ {name}: Offline or unreachable ({e.reason}). Using local cache."
        except Exception as e:
            return False, f"⚠ {name}: Update skipped ({str(e)})"
