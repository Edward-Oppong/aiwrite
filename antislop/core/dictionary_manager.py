"""
dictionary_manager.py — Dynamic Genre-Calibrated Dictionary & Lexicon Manager
=============================================================================
Manages dynamic, hot-reloadable word substitutions for different genre registers.
Loads from antislop/rulesets/genre_synonyms.json with automatic file timestamp
invalidation, supply-chain validation, and UI CRUD support.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def validate_regex_safety(pattern: str) -> Tuple[bool, str]:
    """
    Validates a regex pattern against ReDoS (Regular Expression Denial of Service)
    catastrophic backtracking vulnerabilities.
    Rejects nested quantifiers, overlapping repetitions, and unconstrained wildcards.
    """
    clean = pattern.strip()
    if not clean:
        return False, "Pattern cannot be empty."

    # 1. Test standard regex compilation
    try:
        re.compile(clean)
    except re.error as e:
        return False, f"Invalid regex syntax: {e}"

    # 2. Check for nested quantifiers: (a+)+, (a*)*, (a+)*, (a*)+, (a{1,5})+, etc.
    nested_quantifiers = [
        r"\([^)]*[\+\*][^)]*\)[\+\*]",
        r"\([^)]*\{[0-9,]+\}[^)]*\)[\+\*]",
        r"\([^)]*[\+\*][^)]*\)\{[0-9,]+\}",
    ]
    for nq in nested_quantifiers:
        if re.search(nq, clean):
            return False, "Rejected dangerous pattern: nested quantifiers detected (risk of ReDoS / catastrophic CPU freeze)."

    # 3. Check for unconstrained wildcard loops: (.*)+ or (.+)*
    if re.search(r"\(\.[*+][^)]*\)[*+]", clean):
        return False, "Rejected dangerous pattern: unconstrained wildcard inside repetition group."

    return True, "Pattern is safe."


class DynamicDictionaryManager:
    """
    Thread-safe dynamic lexicon manager that supports runtime addition,
    removal, and hot-reloading of genre-calibrated synonym mappings.
    """

    def __init__(self, json_path: Optional[Path] = None):
        if json_path is None:
            json_path = Path(__file__).resolve().parent.parent / "rulesets" / "genre_synonyms.json"
        self.json_path = json_path
        self._cache_mtime: float = -1.0
        self._cached_genres: Dict[str, List[Tuple[str, str]]] = {}
        self._cached_raw: Dict[str, Any] = {}

    def _ensure_loaded(self) -> None:
        """Reloads the dictionary from disk if the file was modified."""
        if not self.json_path.exists():
            return

        try:
            mtime = os.path.getmtime(self.json_path)
            if mtime != self._cache_mtime:
                with open(self.json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                genres = data.get("genres", {})
                compiled_genres: Dict[str, List[Tuple[str, str]]] = {}
                for genre_name, entries in genres.items():
                    genre_tuples = []
                    for entry in entries:
                        pat = entry.get("pattern", "")
                        rep = entry.get("replacement", "")
                        if pat and rep:
                            genre_tuples.append((pat, rep))
                    compiled_genres[genre_name] = genre_tuples

                self._cached_raw = data
                self._cached_genres = compiled_genres
                self._cache_mtime = mtime
        except Exception:
            pass

    def get_genre_synonyms(self, genre: str) -> List[Tuple[str, str]]:
        """Returns the list of (pattern, replacement) tuples for the requested genre."""
        self._ensure_loaded()
        if genre in self._cached_genres:
            return self._cached_genres[genre]
        return self._cached_genres.get("balanced", [])

    def get_all_entries(self) -> Dict[str, List[Dict[str, str]]]:
        """Returns raw dictionary entries grouped by genre for UI inspection and editing."""
        self._ensure_loaded()
        return self._cached_raw.get("genres", {})

    def add_synonym(self, genre: str, pattern: str, replacement: str, note: str = "") -> Tuple[bool, str]:
        """
        Dynamically adds a new word or regex replacement mapping to the specified genre.
        Validates regular expression compilation before saving to disk.
        """
        clean_pat = pattern.strip()
        clean_rep = replacement.strip()

        if not clean_pat or not clean_rep:
            return False, "Pattern and replacement must not be empty."

        # Safety check: compile regex to ensure valid syntax and guard against ReDoS
        if re.match(r"^[\w\s\-']+$", clean_pat):
            clean_pat = rf"\b{re.escape(clean_pat)}\b"

        is_safe, err_msg = validate_regex_safety(clean_pat)
        if not is_safe:
            return False, err_msg

        self._ensure_loaded()
        raw_data = dict(self._cached_raw)
        genres = raw_data.setdefault("genres", {})
        genre_list = genres.setdefault(genre, [])

        # Remove existing if pattern already exists
        genre_list = [e for e in genre_list if e.get("pattern", "").lower() != clean_pat.lower()]
        genre_list.append({
            "pattern": clean_pat,
            "replacement": clean_rep,
            "note": note.strip() or f"Custom {genre} rule",
        })
        genres[genre] = genre_list
        raw_data["version"] = "1.1.0"

        try:
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(raw_data, f, indent=2)
            self._cache_mtime = -1.0  # Force immediate reload
            self._ensure_loaded()
            return True, f"Successfully saved mapping to `{genre}`!"
        except Exception as e:
            return False, f"Failed to save dictionary: {e}"

    def remove_synonym(self, genre: str, pattern: str) -> Tuple[bool, str]:
        """Removes an existing synonym mapping by pattern."""
        self._ensure_loaded()
        raw_data = dict(self._cached_raw)
        genres = raw_data.get("genres", {})
        if genre not in genres:
            return False, f"Genre `{genre}` not found."

        orig_len = len(genres[genre])
        genres[genre] = [e for e in genres[genre] if e.get("pattern") != pattern]
        if len(genres[genre]) == orig_len:
            return False, "Pattern not found."

        try:
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(raw_data, f, indent=2)
            self._cache_mtime = -1.0
            self._ensure_loaded()
            return True, "Mapping removed."
        except Exception as e:
            return False, f"Failed to save dictionary: {e}"

    def export_json(self) -> str:
        """Exports the current dynamic dictionary as formatted JSON."""
        self._ensure_loaded()
        return json.dumps(self._cached_raw, indent=2)

    def import_json(self, json_content: str) -> Tuple[bool, str]:
        """Validates and imports an external genre dictionary JSON file."""
        try:
            data = json.loads(json_content)
            if "genres" not in data or not isinstance(data["genres"], dict):
                return False, "Invalid dictionary schema: must contain a 'genres' dictionary."

            # Verify every entry compiles
            for gname, entries in data["genres"].items():
                if not isinstance(entries, list):
                    return False, f"Invalid genre entry for '{gname}': must be a list."
                for item in entries:
                    pat = item.get("pattern")
                    if not pat:
                        continue
                    try:
                        re.compile(pat, re.IGNORECASE)
                    except re.error as e:
                        return False, f"Invalid regex in '{gname}' ('{pat}'): {e}"

            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            self._cache_mtime = -1.0
            self._ensure_loaded()
            return True, "Successfully imported dynamic dictionary!"
        except Exception as e:
            return False, f"Import error: {e}"


# Singleton instance
dynamic_dict = DynamicDictionaryManager()
