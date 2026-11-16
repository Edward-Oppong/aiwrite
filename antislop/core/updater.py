from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Default community ruleset feeds (raw GitHub URLs or community endpoints)
DEFAULT_FEEDS = {
    "gptslop_core": "https://raw.githubusercontent.com/AlpinDale/gptslop/main/gptslop.json",
    "sycophancy_hedging": "https://raw.githubusercontent.com/antislop/rulesets/main/sycophancy.json",
    "marketing_puffery": "https://raw.githubusercontent.com/antislop/rulesets/main/puffery.json",
    "deepseek_bilingual": "https://raw.githubusercontent.com/antislop/rulesets/main/deepseek_patterns.json",
}


class RuleUpdater:
    """
    Dynamic Ruleset Sync Engine.
    Periodically fetches and syncs the latest AI slop patterns, buzzwords,
    and agent delimiters from remote community feeds.
    
    Offline-first: If network fails or times out, seamlessly falls back
    to local rules without blocking the user.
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
        """
        active_feeds = feeds or DEFAULT_FEEDS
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

        return logs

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
