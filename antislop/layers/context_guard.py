from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# Literal / physical contexts where words like "delve" or "tapestry" are factual, not slop
LITERAL_EXEMPTIONS = [
    # Literal archaeology / physical digging: "delve into the cave/earth/ground/soil/cavern"
    (r"\bdelve(?:s|d|ing)?\s+into\s+(?:the\s+)?(?:cave|cavern|earth|ground|soil|mine|depths|trench|abyss)\b", "delve"),
    # Legal document context: "last will and testament", "testamentary trust"
    (r"\b(?:last\s+will\s+and\s+testament|testamentary|new\s+testament|old\s+testament)\b", "testament"),
    # Textile / literal weaving context: "woven tapestry", "tapestry of silk/wool/threads"
    (r"\b(?:woven|wool|silk|fabric|cotton|embroidery|threads?|cloth)\s+(?:tapestry|tapestries)\b", "tapestry"),
    # Literal navigation / marine: "navigate the ship/vessel/river/channel/waters"
    (r"\bnavigat(?:e|ed|ing|es)\s+(?:the\s+)?(?:ship|vessel|boat|river|channel|waters|ocean|sea|straits)\b", "navigate"),
    # Mechanical / physics leverage: "leverage of the lever/fulcrum/pulley/torque"
    (r"\b(?:mechanical|fulcrum|lever|torque|arm|pulley)\s+leverage\b", "leverage"),
    # Financial M&A / legal synergy: "synergies of the merger/acquisition" with concrete dollars
    (r"\b(?:cost|revenue|tax)\s+synergies?\s+of\s+\$?\d+", "synergy"),
    # Scientific / genomics: next-generation sequencing, sequencers, therapeutics, NGS
    (r"\bnext-generation\s+(?:sequencing|sequencer|sequencers|technology|technologies|therapeutics|vaccines|phenotyping|proteomics)\b", "next-generation"),
    # Direct mention with acronym: "Next-generation sequencing (NGS)"
    (r"\bnext-generation\s+(?:sequencing\s+)?\(NGS\)", "next-generation"),
    # Scientific/optimization/ecology landscape: "energy landscape", "fitness landscape", "topographic landscape"
    (r"\b(?:energy|fitness|loss|topographic|urban|rural|alpine|coastal|political|desert)\s+landscape\b", "landscape"),
    # Statistical robustness: "robust regression", "robust standard errors", "robustness check"
    (r"\brobust\s+(?:regression|standard\s+errors?|estimator|estimation|control|optimization)\b", "robust"),
    # Clinical trials: "pivotal trial", "pivotal Phase 3"
    (r"\bpivotal\s+(?:trial|trials|study|phase\s+(?:2|3|II|III))\b", "pivotal"),
]


class ContextGuard:
    """
    Context-Aware Disambiguation & World Englishes Guard.
    Prevents false positives when words that are often AI clichés are used
    in their literal, legal, scientific, or physical sense, OR when authentic
    regional dialects (South Asian, West African, Philippine, etc.) are used.
    """

    def __init__(self, ruleset_dir: Optional[Path] = None):
        self.compiled_exemptions = [
            (re.compile(pattern, re.IGNORECASE), keyword)
            for pattern, keyword in LITERAL_EXEMPTIONS
        ]
        
        self.dialect_rules: List[Dict[str, Any]] = []
        self._load_esl_guard(ruleset_dir)

    def _load_esl_guard(self, ruleset_dir: Optional[Path] = None) -> None:
        """Load regional World English patterns from esl_guard.json."""
        if ruleset_dir is None:
            ruleset_dir = Path(__file__).resolve().parent.parent / "rulesets"
        
        guard_file = ruleset_dir / "esl_guard.json"
        if not guard_file.exists():
            return

        try:
            with open(guard_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            regional = data.get("regional_dialects", {})
            for dialect_key, details in regional.items():
                region_name = details.get("region", dialect_key)
                note = details.get("note", "")
                for pat in details.get("patterns", []):
                    # Compile word-boundary regex
                    rx = re.compile(rf"\b{re.escape(pat)}\b", re.IGNORECASE)
                    self.dialect_rules.append({
                        "dialect": dialect_key,
                        "region": region_name,
                        "phrase": pat,
                        "regex": rx,
                        "note": note,
                    })

            # Also compile academic ESL formalisms
            for form in data.get("academic_esl_formalisms", []):
                rx = re.compile(rf"\b{re.escape(form)}\b", re.IGNORECASE)
                self.dialect_rules.append({
                    "dialect": "academic_esl",
                    "region": "International / Academic ESL",
                    "phrase": form,
                    "regex": rx,
                    "note": "Standard formal discourse marker in academic English.",
                })
        except Exception:
            # Fallback gracefully if corrupted
            pass

    def is_exempt(self, text: str, match_span: Tuple[int, int]) -> bool:
        """
        Inspects the surrounding window of the match to check if it matches
        a known literal, legal, physical, or regional dialect exemption pattern,
        or occurs inside a URL, citation reference, or bibliography entry.
        """
        start, end = match_span

        # 0. Check if match is inside a URL
        # Expand backwards to find protocol or check line
        line_start = text.rfind("\n", 0, start)
        line_start = 0 if line_start == -1 else line_start + 1
        line_end = text.find("\n", end)
        line_end = len(text) if line_end == -1 else line_end
        current_line = text[line_start:line_end]

        # URL check: if the match is inside http://, https://, or www.
        for url_match in re.finditer(r"(?:https?://|www\.)[^\s<>\"')]+", current_line):
            url_abs_start = line_start + url_match.start()
            url_abs_end = line_start + url_match.end()
            if url_abs_start <= start and end <= url_abs_end:
                return True

        # Bibliography / Reference list line check (starts with citation bullet, doi, or author year format)
        if re.match(r"^\s*(?:[-*•]|\d+\.|\(\d+\)|\[\d+\])\s+[A-Z][a-z]+.*?\(\d{4}\)", current_line) or "doi.org" in current_line:
            # Matches in citation entry titles/URLs are exempt
            return True

        # Window of 120 characters before and after for context
        window_start = max(0, start - 120)
        window_end = min(len(text), end + 120)
        window = text[window_start:window_end]

        # 1. Check literal/physical context regexes
        for regex, _ in self.compiled_exemptions:
            if regex.search(window):
                return True

        # 2. Check dialect exemptions in window
        matched_chunk = text[start:end].strip().lower()
        for rule in self.dialect_rules:
            # If the match itself is a protected dialect phrase, exempt it
            if matched_chunk == rule["phrase"].lower():
                return True
            # Or if surrounding context matches a dialect phrase
            if rule["regex"].search(window):
                return True

        return False

    def detect_world_englishes(self, text: str) -> List[Dict[str, Any]]:
        """
        Identifies authentic regional dialect markers present in the text
        to affirm linguistic diversity and protect against monocultural bias.
        """
        detected = []
        for rule in self.dialect_rules:
            for match in rule["regex"].finditer(text):
                detected.append({
                    "dialect": rule["dialect"],
                    "region": rule["region"],
                    "phrase": match.group(0),
                    "span": match.span(),
                    "note": rule["note"],
                })
        return detected
