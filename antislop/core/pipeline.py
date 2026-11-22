from __future__ import annotations

from typing import List, Optional

from antislop.adapters.latex_adapter import mask_latex_and_typst
from antislop.adapters.text_adapter import mask_markdown_code_spans
from antislop.core.config import AntislopConfig
from antislop.core.types import Diagnostic, DiagnosticSeverity, SlopReport
from antislop.core.updater import RuleUpdater
from antislop.layers.deterministic_fixer import DeterministicFixer
from antislop.layers.lexical_matcher import LexicalMatcher
from antislop.layers.stylometrics import StylometricsEngine
from antislop.layers.unicode_sanitizer import UnicodeSanitizer
from antislop.layers.wikipedia_matcher import WikipediaMatcher


SEVERITY_PENALTIES = {
    DiagnosticSeverity.CRITICAL: 25.0,
    DiagnosticSeverity.HIGH: 15.0,
    DiagnosticSeverity.MEDIUM: 8.0,
    DiagnosticSeverity.LOW: 3.0,
    DiagnosticSeverity.INFO: 0.0,
}


class AntislopPipeline:
    """
    Unified Multimodal Anti-Slop Pipeline.
    Coordinates Layer 0 (Unicode), Layer 1 (Lexical & Wikipedia), and Layer 2 (Stylometrics).
    """

    def __init__(self, config: AntislopConfig | None = None):
        self.config = config or AntislopConfig()
        self.unicode_layer = UnicodeSanitizer(self.config.unicode)
        self.lexical_layer = LexicalMatcher(self.config.lexical)
        self.wikipedia_layer = WikipediaMatcher(self.config.wikipedia)
        self.stylometrics_layer = StylometricsEngine(self.config.stylometrics)
        self.fixer = DeterministicFixer()

        # Dynamic daily auto-update check (offline-friendly, non-blocking)
        if getattr(self.config, "auto_update", None) and self.config.auto_update.enabled:
            try:
                updater = RuleUpdater(interval_hours=self.config.auto_update.interval_hours)
                update_logs = updater.check_and_update(feeds=self.config.auto_update.feeds or None)
                if any("Updated" in msg for msg in update_logs):
                    self.lexical_layer.rules = self.lexical_layer._load_rules()
            except Exception:
                pass

    def update_rulesets(self, feeds: Optional[dict] = None) -> List[str]:
        """Force an immediate ruleset update from remote feeds."""
        updater = RuleUpdater()
        logs = updater.force_update(feeds=feeds)
        self.lexical_layer.rules = self.lexical_layer._load_rules()
        return logs

    def reload_rulesets(self) -> int:
        """Hot-reload rules from disk without network fetch."""
        return self.lexical_layer.reload_rules()

    def analyze(self, text: str, auto_sanitize: bool = True, deep_fix: bool = False) -> SlopReport:
        if not text or not text.strip():
            return SlopReport(score=100.0, status="PASSED", remediated_text=text)

        all_diagnostics: List[Diagnostic] = []

        # Layer 0: Unicode Sanitization & Delimiter Detection
        sanitized_text, unicode_diags = self.unicode_layer.sanitize(text)
        all_diagnostics.extend(unicode_diags)

        # Target text for analysis: analyze cleaned text to avoid double-penalizing stripped artifacts
        target_text = sanitized_text if auto_sanitize else text

        # Mask code blocks, inline backticks, and LaTeX/Typst math so non-prose is not penalized as slop
        prose_text = mask_markdown_code_spans(target_text)
        prose_text = mask_latex_and_typst(prose_text)

        # Layer 1A: Lexical Cliches
        lexical_diags = self.lexical_layer.scan(prose_text)
        all_diagnostics.extend(lexical_diags)

        # Layer 1B: Wikipedia WP:AISIGNS Patterns
        wiki_diags = self.wikipedia_layer.scan(prose_text)
        all_diagnostics.extend(wiki_diags)

        # Layer 2: Stylometrics & Entropy
        metrics, stylo_diags = self.stylometrics_layer.analyze(
            prose_text, diagnostic_count=len(all_diagnostics)
        )
        all_diagnostics.extend(stylo_diags)

        # Optional: Deep deterministic fix pass (structural repairs)
        fix_log: List[str] = []
        final_text = sanitized_text
        if deep_fix:
            final_text, fix_log = self.fixer.fix(sanitized_text)

        # Compute Composite Quality Score (0 to 100)
        total_penalty = sum(SEVERITY_PENALTIES.get(d.severity, 0.0) for d in all_diagnostics)
        raw_score = 100.0 - total_penalty
        score = max(0.0, min(100.0, raw_score))

        # Status determination
        if score >= 85.0:
            status = "PASSED"
        elif score >= 60.0:
            status = "FLAGGED"
        else:
            status = "REJECTED"

        return SlopReport(
            score=score,
            status=status,
            diagnostics=all_diagnostics,
            metrics=metrics,
            remediated_text=final_text,
            fix_log=fix_log,
        )
