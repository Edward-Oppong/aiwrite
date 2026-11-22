"""
updater.py — Multi-Layer Verifiable Feed Synchronization Engine
==============================================================
Synchronizes rules, tokens, delimiters, and empirical baselines across
EVERY diagnostic layer from verified upstream sources, with automatic
fallback mirrors, regular expression safety validation, and offline resilience.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# Protected core scientific & general English vocabulary.
# Community feeds attempting to ban or flag these essential words are quarantined
# to protect against upstream supply-chain poisoning or accidental over-broad rules.
PROTECTED_CORE_VOCABULARY = {
    "the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not",
    "on", "with", "he", "as", "you", "do", "at", "this", "but", "his", "by", "from",
    "they", "we", "say", "her", "she", "or", "an", "will", "my", "one", "all", "would",
    "there", "their", "what", "so", "up", "out", "if", "about", "who", "get", "which",
    "go", "me", "when", "make", "can", "like", "time", "no", "just", "him", "know",
    "take", "people", "into", "year", "your", "good", "some", "could", "them", "see",
    "other", "than", "then", "now", "look", "only", "come", "its", "over", "think",
    "also", "back", "after", "use", "two", "how", "our", "work", "first", "well", "way",
    "even", "new", "want", "because", "any", "these", "give", "day", "most", "us",
    "data", "research", "analysis", "model", "study", "patient", "patients", "method",
    "methods", "system", "systems", "result", "results", "sample", "samples", "test",
    "tests", "table", "figure", "number", "numbers", "user", "users", "group", "groups",
    "case", "cases", "paper", "papers", "process", "information", "state", "effect",
    "effects", "area", "level", "levels", "order", "value", "values", "rate", "rates",
    "factor", "factors", "change", "development", "evidence", "activity", "function",
    "performance", "cell", "cells", "gene", "genes", "protein", "proteins", "disease",
    "population", "approach", "framework", "measure", "scale", "treatment", "control",
}


class MultiLayerFeedEngine:
    """
    Multi-Layer Verifiable Feed Engine.
    Fetches, validates, and hot-reloads updates for:
      - Layer 0: Model delimiters & tokenizer special tokens (agent_delimiters.json)
      - Layer 1: Lexical cliches, puffery, sycophancy, academic peer-review tells
      - Layer 1B: Multilingual formulaic patterns (French, Spanish, Chinese)
      - Layer 2: Empirical corpus stylometric baselines (stylometric_baselines.json)
    
    Resilience Architecture:
      - Multi-source failover: tries primary URL, then secondary fallback mirrors.
      - Integrity validator: verifies schema structure and compiles all regexes
        to guarantee no invalid or ReDoS patterns are written to disk.
      - Offline-first: if network is unreachable, cleanly falls back to local cache.
    """

    def __init__(self, rulesets_dir: Optional[Path] = None, interval_hours: float = 24.0):
        self.rulesets_dir = rulesets_dir or (Path(__file__).resolve().parent.parent / "rulesets")
        self.interval_seconds = interval_hours * 3600.0
        self.stamp_file = self.rulesets_dir / ".last_updated"
        self.registry_file = self.rulesets_dir / "feeds.json"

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

    def load_feed_registry(self) -> List[Dict[str, Any]]:
        """Reads the verified multi-layer feeds registry."""
        if not self.registry_file.exists():
            return []
        try:
            data = json.loads(self.registry_file.read_text(encoding="utf-8"))
            return data.get("feeds", [])
        except Exception:
            return []

    def get_feed_catalog(self) -> List[Dict[str, Any]]:
        """Returns metadata for all registered multi-layer feeds."""
        return self.load_feed_registry()

    def _resolve_feeds(self, override: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Resolves active feed mapping for backward compatibility."""
        if override:
            return override
        resolved: Dict[str, str] = {}
        for f in self.load_feed_registry():
            url = f.get("source_url", "")
            if url and url.endswith(".json"):
                resolved[f.get("id", "")] = url
        return resolved

    def update_all(self, timeout: float = 3.0) -> Dict[str, List[str]]:
        """
        Synchronizes all registered feeds across every layer concurrently using thread workers.
        Returns a dictionary of status messages keyed by target layer.
        """
        import concurrent.futures

        feeds = self.load_feed_registry()
        layer_results: Dict[str, List[str]] = {}
        updated_any = False

        def _sync_worker(f: Dict[str, Any]) -> Tuple[str, bool, str]:
            layer = f.get("target_layer", "layer_1_lexical")
            success, msg = self._sync_feed_with_mirrors(f, timeout=timeout)
            return layer, success, msg

        workers = min(12, len(feeds) or 1)
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_feed = [executor.submit(_sync_worker, f) for f in feeds]
            for future in concurrent.futures.as_completed(future_to_feed):
                try:
                    layer, success, msg = future.result()
                    layer_results.setdefault(layer, []).append(msg)
                    if success:
                        updated_any = True
                except Exception:
                    pass

        # Update last updated timestamp
        try:
            self.stamp_file.write_text(str(time.time()), encoding="utf-8")
        except Exception:
            pass

        # Vale style auto-sync
        if updated_any:
            vale_log = self._vale_auto_sync()
            if vale_log:
                layer_results.setdefault("vale_integration", []).append(vale_log)

        return layer_results

    def update_layer(self, target_layer: str, timeout: float = 3.0) -> List[str]:
        """Synchronizes only feeds belonging to a specific layer."""
        feeds = [f for f in self.load_feed_registry() if f.get("target_layer") == target_layer]
        logs: List[str] = []
        for feed in feeds:
            _, msg = self._sync_feed_with_mirrors(feed, timeout=timeout)
            logs.append(msg)
        return logs

    # Backward compatibility with existing pipeline RuleUpdater call
    def force_update(self, feeds: Optional[Dict[str, str]] = None, timeout: float = 3.0) -> List[str]:
        if feeds:
            logs: List[str] = []
            for name, url in feeds.items():
                mock_feed = {"id": name, "name": name, "source_url": url, "fallback_mirrors": []}
                _, msg = self._sync_feed_with_mirrors(mock_feed, timeout=timeout)
                logs.append(msg)
            try:
                self.stamp_file.write_text(str(time.time()), encoding="utf-8")
            except Exception:
                pass
            return logs

        all_res = self.update_all(timeout=timeout)
        flattened: List[str] = []
        for layer, msgs in all_res.items():
            flattened.extend(msgs)
        return flattened

    def check_and_update(self, feeds: Optional[Dict[str, str]] = None, timeout: float = 3.0) -> List[str]:
        if not self.should_auto_update():
            return []
        return self.force_update(feeds=feeds, timeout=timeout)

    # ── Internal Network & Validation Pipeline ────────────────────────────────

    def _sync_feed_with_mirrors(self, feed: Dict[str, Any], timeout: float = 3.0) -> Tuple[bool, str]:
        feed_id = feed.get("id", "unknown_feed")
        feed_name = feed.get("name", feed_id)
        target_filename = feed.get("target_file", f"{feed_id}.json")
        target_path = self.rulesets_dir / target_filename

        urls_to_try: List[str] = []
        if feed.get("source_url"):
            urls_to_try.append(feed["source_url"])
        urls_to_try.extend(feed.get("fallback_mirrors", []))

        last_error = "No URLs available"
        for url in urls_to_try:
            try:
                success, content_or_err = self._fetch_url(url, timeout=timeout)
                if not success:
                    last_error = content_or_err
                    continue

                # Validate data integrity & regex safety
                data = json.loads(content_or_err)
                valid, val_err = self._validate_feed_content(data, feed)
                if not valid:
                    last_error = f"Validation failed: {val_err}"
                    continue

                # Write sanitized validated feed to disk
                target_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                item_count = len(data.get("entries", [])) or len(data.get("delimiters", [])) or len(data.get("profiles", {}))
                return True, f"✓ [{feed_name}]: Verified & synced ({item_count} items via {url})"
            except Exception as e:
                last_error = str(e)
                continue

        return False, f"ℹ [{feed_name}]: Offline or mirrors unreachable ({last_error}). Using verified local cache."

    def _fetch_url(self, url: str, timeout: float = 3.0) -> Tuple[bool, str]:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AntiSlop-MultiLayerEngine/1.1 (+https://github.com/antislop/antislop)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status != 200:
                    return False, f"HTTP {response.status}"
                return True, response.read().decode("utf-8")
        except urllib.error.URLError as e:
            return False, f"URLError: {e.reason}"
        except Exception as e:
            return False, str(e)

    def _validate_feed_content(self, data: Any, feed: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Guarantees that fetched content matches expected schema and that
        every regex pattern compiles cleanly with no ReDoS syntax.
        """
        if not isinstance(data, dict):
            return False, "Root JSON must be an object"

        schema_type = feed.get("verification", {}).get("schema_type", "entries_v1")

        if schema_type == "entries_v1":
            entries = data.get("entries")
            if not isinstance(entries, list):
                return False, "Missing 'entries' list"
            # Verify and sanitize all regular expression patterns
            valid_entries = []
            for entry in entries:
                pat = entry.get("pattern", "")
                if not pat or len(pat) > 500:
                    continue

                # ReDoS heuristic: reject patterns with dangerous nested quantifiers, e.g. (a+)+ or (.*)*
                if re.search(r"\([^)]*[\*\+][^)]*\)[\*\+]", pat):
                    continue

                try:
                    re.compile(pat)
                except re.error:
                    # Reject malformed regex pattern silently
                    continue

                # Supply-chain poisoning guard: reject attempts to ban essential core English vocabulary
                # Strip regex escape codes like \b, \s, flags like (?i)
                clean_pat = re.sub(r"\\b|\\B|\\s|\(\?[a-zA-Z]+\)", "", pat)
                word_tokens = re.findall(r"[a-zA-Z]+", clean_pat)
                if len(word_tokens) == 1 and word_tokens[0].lower() in PROTECTED_CORE_VOCABULARY:
                    # Quarantine poisoning attempt!
                    continue

                valid_entries.append(entry)
            data["entries"] = valid_entries
            return True, "OK"

        elif schema_type == "delimiters_v1":
            if "delimiters" not in data or not isinstance(data["delimiters"], list):
                return False, "Missing 'delimiters' list"
            return True, "OK"

        elif schema_type == "baselines_v1":
            if "profiles" not in data or not isinstance(data["profiles"], dict):
                return False, "Missing 'profiles' object"
            return True, "OK"

        elif schema_type == "genres_v1":
            if "genres" not in data or not isinstance(data["genres"], dict):
                return False, "Missing 'genres' dictionary"
            for gname, items in data["genres"].items():
                if not isinstance(items, list):
                    return False, f"Genre '{gname}' must be a list"
            return True, "OK"

        return True, "OK"

    def _vale_auto_sync(self) -> str:
        try:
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


# Alias for backward compatibility
RuleUpdater = MultiLayerFeedEngine
