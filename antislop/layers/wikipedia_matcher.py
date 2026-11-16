from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List

from antislop.core.config import WikipediaConfig
from antislop.core.types import Diagnostic, DiagnosticSeverity


class WikipediaMatcher:
    """
    Layer 1B: Wikipedia WikiProject AI Cleanup (WP:AISIGNS) Detector.
    Scans for structural, rhetorical, and attribution tells.
    """

    def __init__(self, config: WikipediaConfig | None = None):
        self.config = config or WikipediaConfig()
        self.rules = self._load_rules()

    def _load_rules(self) -> List[Dict]:
        ruleset_path = Path(__file__).resolve().parent.parent / "rulesets" / "wikipedia_signs.json"
        if not ruleset_path.exists():
            return []
        try:
            with open(ruleset_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("rules", [])
        except Exception:
            return []

    def scan(self, text: str) -> List[Diagnostic]:
        if not self.config.enabled or not text:
            return []

        diagnostics: List[Diagnostic] = []

        for rule in self.rules:
            rule_id = rule.get("id", "WP_UNKNOWN")

            # Check individual config flags
            if rule_id == "WP_TRAILING_PARTICIPLE" and not self.config.check_trailing_participles:
                continue
            if rule_id == "WP_FALSE_DICHOTOMY" and not self.config.check_false_dichotomies:
                continue
            if rule_id == "WP_VAGUE_ATTRIBUTION" and not self.config.check_vague_attributions:
                continue
            if rule_id == "WP_CLICHE_SECTION_TITLE" and not self.config.check_cliche_sections:
                continue
            if rule_id == "WP_RULE_OF_THREE_LISTICLE" and not self.config.check_rule_of_three:
                continue

            pattern = rule.get("pattern")
            if not pattern:
                continue

            severity = DiagnosticSeverity(rule.get("severity", "MEDIUM"))
            message = rule.get("message", "Wikipedia AI tell detected.")
            suggestion = rule.get("suggestion", "")

            try:
                regex = re.compile(pattern)
                for match in regex.finditer(text):
                    diagnostics.append(
                        Diagnostic(
                            layer="wikipedia",
                            rule_id=rule_id,
                            message=message,
                            severity=severity,
                            span=match.span(),
                            match_text=match.group(0).strip(),
                            suggestion=suggestion,
                            metadata={"category": rule.get("category")},
                        )
                    )
            except re.error:
                continue

        return diagnostics
