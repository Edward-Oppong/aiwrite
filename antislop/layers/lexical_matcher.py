from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

from antislop.core.config import LexicalConfig
from antislop.core.types import Diagnostic, DiagnosticSeverity
from antislop.layers.context_guard import ContextGuard


class LexicalMatcher:
    """
    Layer 1A: Lexical & Phrase-Level Cliché Detection.
    Scans for overused GPT vocabulary, throat-clearing openers, and em-dash overuse.
    Includes context-aware disambiguation to avoid false positives on literal/legal terms.
    """

    def __init__(self, config: LexicalConfig | None = None):
        self.config = config or LexicalConfig()
        self.context_guard = ContextGuard()
        self.rules = self._load_rules()

    def _load_rules(self) -> List[Dict]:
        rules: List[Dict] = []
        rulesets_dir = Path(__file__).resolve().parent.parent / "rulesets"

        # Special files handled by other dedicated layers or reference files
        ignored_files = {"agent_delimiters.json", "wikipedia_signs.json", "esl_guard.json"}

        if rulesets_dir.exists():
            for json_path in sorted(rulesets_dir.glob("*.json")):
                if json_path.name in ignored_files:
                    continue
                try:
                    with open(json_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    ruleset_name = data.get("name", json_path.stem)
                    entries = data.get("entries", [])
                    for entry in entries:
                        entry_copy = dict(entry)
                        entry_copy["ruleset"] = ruleset_name
                        rules.append(entry_copy)
                except Exception:
                    pass

        # Add custom rules from config
        for custom in self.config.custom_banned_patterns:
            rules.append({
                "pattern": custom.get("pattern", ""),
                "severity": custom.get("severity", "HIGH"),
                "category": "custom",
                "ruleset": "custom",
                "message": custom.get("message", "Custom banned pattern detected."),
                "suggestion": custom.get("suggestion", "")
            })

        # Deduplicate exact/normalized pattern collisions (keep highest severity)
        sev_rank = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}
        deduped: Dict[str, Dict] = {}
        for r in rules:
            pat = r.get("pattern", "")
            if not pat:
                continue
            norm = re.sub(r"\(\?[a-z]+\)|\\b|\\s\+|\\s\*|\\", " ", pat).strip().lower()
            norm = re.sub(r"\s+", " ", norm)
            existing = deduped.get(norm)
            if existing is None or sev_rank.get(r.get("severity", "MEDIUM"), 2) > sev_rank.get(existing.get("severity", "MEDIUM"), 2):
                deduped[norm] = r
        return list(deduped.values())

    def reload_rules(self) -> int:
        """Hot-reloads all JSON rules from rulesets directory."""
        self.rules = self._load_rules()
        return len(self.rules)

    def scan(self, text: str) -> List[Diagnostic]:
        if not self.config.enabled or not text:
            return []

        diagnostics: List[Diagnostic] = []

        # 1. Scan lexical patterns
        for rule in self.rules:
            pattern = rule.get("pattern")
            if not pattern:
                continue
            severity = DiagnosticSeverity(rule.get("severity", "MEDIUM"))
            message = rule.get("message", "Overused AI phrase detected.")
            suggestion = rule.get("suggestion", "")

            try:
                regex = re.compile(pattern, re.IGNORECASE)
                for match in regex.finditer(text):
                    # Context Guard check: avoid literal or legal false positives
                    if self.context_guard.is_exempt(text, match.span()):
                        continue

                    diagnostics.append(
                        Diagnostic(
                            layer="lexical",
                            rule_id="LEXICAL_CLICHE",
                            message=message,
                            severity=severity,
                            span=match.span(),
                            match_text=match.group(0),
                            suggestion=suggestion,
                            metadata={"category": rule.get("category"), "ruleset": rule.get("ruleset")},
                        )
                    )
            except re.error:
                continue

        # Deduplicate overlapping lexical spans (keep highest severity, then longest match)
        sev_order = {
            DiagnosticSeverity.CRITICAL: 4,
            DiagnosticSeverity.HIGH: 3,
            DiagnosticSeverity.MEDIUM: 2,
            DiagnosticSeverity.LOW: 1,
            DiagnosticSeverity.INFO: 0,
        }
        diagnostics.sort(
            key=lambda d: (
                -sev_order.get(d.severity, 0),
                -(d.span[1] - d.span[0]) if d.span else 0,
                d.span[0] if d.span else 0,
            )
        )
        non_overlapping: List[Diagnostic] = []
        for d in diagnostics:
            if not d.span:
                non_overlapping.append(d)
                continue
            s0, e0 = d.span
            if any(s0 < es and e0 > ss for prev in non_overlapping if prev.span for ss, es in [prev.span]):
                continue
            non_overlapping.append(d)
        non_overlapping.sort(key=lambda d: d.span[0] if d.span else 0)
        diagnostics = non_overlapping

        # 2. Em-Dash Frequency Check
        words = text.split()
        word_count = len(words)
        if word_count > 50:
            em_dashes = len(re.findall(r"—|--", text))
            em_dash_rate = (em_dashes / word_count) * 1000
            if em_dash_rate > self.config.max_em_dashes_per_1000_words:
                diagnostics.append(
                    Diagnostic(
                        layer="lexical",
                        rule_id="EXCESSIVE_EM_DASHES",
                        message=(
                            f"Excessive em-dash density: {em_dash_rate:.1f} per 1,000 words "
                            f"(limit: {self.config.max_em_dashes_per_1000_words}). "
                            "Typical AI punctuation tell."
                        ),
                        severity=DiagnosticSeverity.MEDIUM,
                        span=(0, len(text)),
                        match_text=f"{em_dashes} em-dashes",
                        suggestion="Replace em-dashes with commas, parentheses, or separate sentences.",
                        metadata={"rate": em_dash_rate, "count": em_dashes},
                    )
                )

        return diagnostics
