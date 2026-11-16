from __future__ import annotations

import math
import re
from collections import Counter
from typing import List, Tuple

from antislop.core.config import StylometricsConfig
from antislop.core.types import Diagnostic, DiagnosticSeverity, MetricResult


class StylometricsEngine:
    """
    Layer 2: Stylometrics & Entropy Engine.
    Computes burstiness (sentence variance), lexical entropy, and vocabulary richness.
    """

    def __init__(self, config: StylometricsConfig | None = None):
        self.config = config or StylometricsConfig()

    def analyze(self, text: str, diagnostic_count: int = 0) -> Tuple[MetricResult, List[Diagnostic]]:
        diagnostics: List[Diagnostic] = []
        if not text.strip():
            return MetricResult(), []

        # 1. Tokenize into sentences and words
        sentences = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip()) > 3]
        words = re.findall(r"\b\w+\b", text.lower())

        total_words = len(words)
        total_sentences = len(sentences)

        if total_words == 0 or total_sentences == 0:
            return MetricResult(total_words=total_words, total_sentences=total_sentences), []

        # 2. Burstiness (Standard Deviation of sentence lengths in words)
        sentence_lengths = [len(re.findall(r"\b\w+\b", s)) for s in sentences]
        mean_len = sum(sentence_lengths) / total_sentences
        variance = sum((l - mean_len) ** 2 for l in sentence_lengths) / total_sentences
        burstiness = math.sqrt(variance)

        # 3. Lexical Entropy & Type-Token Ratio
        word_counts = Counter(words)
        ttr = len(word_counts) / total_words

        # Normalized Shannon entropy H
        entropy = 0.0
        for count in word_counts.values():
            p = count / total_words
            entropy -= p * math.log2(p)

        max_possible_entropy = math.log2(total_words) if total_words > 1 else 1.0
        normalized_entropy = entropy / max_possible_entropy if max_possible_entropy > 0 else 0.0

        # 4. Slop density (violations per 100 words)
        slop_density = (diagnostic_count / total_words) * 100 if total_words > 0 else 0.0

        # 5. Em-dash rate per 1,000 words
        em_dashes = len(re.findall(r"—|--", text))
        em_dash_rate = (em_dashes / total_words) * 1000 if total_words > 0 else 0.0

        metrics = MetricResult(
            burstiness=burstiness,
            lexical_entropy=normalized_entropy,
            type_token_ratio=ttr,
            slop_density=slop_density,
            em_dash_rate=em_dash_rate,
            total_words=total_words,
            total_sentences=total_sentences,
        )

        # Flag warnings if text is substantial (> 80 words) and cadence is unnaturally uniform
        if total_words >= 80 and total_sentences >= 4:
            if burstiness < self.config.min_burstiness:
                diagnostics.append(
                    Diagnostic(
                        layer="stylometrics",
                        rule_id="LOW_BURSTINESS",
                        message=(
                            f"Low burstiness score ({burstiness:.1f} < {self.config.min_burstiness}). "
                            "Sentences have uniform lengths, creating a monotonous, robotic cadence."
                        ),
                        severity=DiagnosticSeverity.MEDIUM,
                        span=(0, len(text)),
                        match_text=f"Mean sentence length: {mean_len:.1f} words (variance: {variance:.1f})",
                        suggestion="Vary sentence lengths: mix short, punchy statements with longer periodic sentences.",
                    )
                )

            if normalized_entropy < self.config.min_entropy:
                diagnostics.append(
                    Diagnostic(
                        layer="stylometrics",
                        rule_id="LOW_LEXICAL_ENTROPY",
                        message=(
                            f"Low lexical entropy ({normalized_entropy:.2f} < {self.config.min_entropy}). "
                            "Text shows vocabulary stagnation and repetitive wording."
                        ),
                        severity=DiagnosticSeverity.LOW,
                        span=(0, len(text)),
                        suggestion="Increase vocabulary richness and reduce redundant phrasing.",
                    )
                )

        return metrics, diagnostics
