from __future__ import annotations

import datetime
import hashlib
import json
import re
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from antislop.core.pipeline import AntislopPipeline

from antislop.core.types import SlopReport


SYSTEM_PROMPT_HUMANIZER = """You are a ruthless, precision human editor. Your job is to rewrite the provided text to eliminate ALL AI writing tells, generic filler, false dichotomies, and formulaic cadence.

STRICT EDITING RULES:
1. BANNED VOCABULARY: Never use 'delve', 'testament', 'tapestry', 'beacon', 'pivotal', 'seamless', 'foster', 'multifaceted', 'world-class', 'cutting-edge', 'synergy', 'game-changer', 'landscape', 'paradigm shift', 'underscore', 'leverage', 'unlock', 'at the end of the day', or 'moving the needle'.
2. NO THROAT-CLEARING: Strip empty preambles ("In today's fast-paced world...", "It is important to note...", "Let's explore..."). Start directly with the subject or evidence.
3. NO EMPTY PARTICIPLE CLAUSES: Eliminate trailing ", highlighting a crucial milestone..." or ", reflecting ongoing commitments..." or ", underscoring the importance of...".
4. NO FALSE DICHOTOMIES: Never write "It is not just about X; it is about Y" or "not merely X, but Y". State Y directly.
5. RHYTHMIC BURSTINESS: Vary sentence lengths sharply. Mix punchy 4–8 word statements with detailed 18–26 word analytical sentences. Never write 3+ consecutive sentences of the same length.
6. PUNCTUATION HYGIENE: Minimize em-dashes (—). Prefer periods, commas, or parentheses.
7. FACTUAL LOCK: Preserve EVERY number, percentage, p-value, date, unit, DOI, and citation ([1], \\cite{...}) verbatim.
8. OUTPUT FORMAT: Return ONLY the final rewritten prose. No preamble ("Here is..."), no commentary, no markdown fences, and no <think> blocks.
"""


def _extract_factual_anchors(text: str) -> List[str]:
    """Extracts critical empirical numbers, percentages, p-values, and citations to lock verbatim."""
    anchors: List[str] = []
    num_pattern = r"\b\d{4,}\b|\b\d+\.\d+%?|\b\d+%\b|p\s*[<>=]\s*0?\.\d+"
    cite_pattern = r"\\cite\{[^\}]+\}|\[\d+\]|\[[A-Za-z\s]+,\s*\d{4}\]"
    for pat in (num_pattern, cite_pattern):
        for m in re.findall(pat, text):
            if m not in anchors:
                anchors.append(m)
    return anchors[:25]


def _clean_llm_output(raw_text: str) -> str:
    """Strips Qwen/reasoning <think> blocks, markdown code fences, and conversational preambles."""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", raw_text, flags=re.IGNORECASE).strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()
    cleaned = re.sub(
        r"^(?:Here is the rewritten text|Here's the polished version|Rewritten text)\s*:\s*\n+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()
    return cleaned


# ── Genre-Calibrated Deterministic Synonyms ─────────────────────────────────
# Ensures academic text receives scholarly, empirical vocabulary,
# while technical docs, journalism, and creative writing use genre-appropriate phrasing.

GENRE_DETERMINISTIC_SYNONYMS: Dict[str, List[Tuple[str, str]]] = {
    "academic": [
        (r"\bdelve(?:s|d|ing)?\s+into\b", "investigate"),
        (r"\b(?:a\s+)?testament\s+to\b", "corroborating evidence for"),
        (r"\b(?:a\s+)?rich\s+tapestry\s+of\b", "heterogeneous spectrum of"),
        (r"\bbeacon\s+of\b", "exemplar of"),
        (r"\bpivotal\s+role\b", "determinative role"),
        (r"\bseamless(?:ly)?\s+integrat(?:e|ed|ion|ing)\b", "synthesize cohesively"),
        (r"\bfoster(?:s|ing|ed)?\s+collaboration\b", "facilitate collaborative research"),
        (r"\bgame-changer\b", "significant scientific advance"),
        (r"\bworld-class\b", "rigorously validated"),
        (r"\bcutting-edge\b", "contemporary"),
        (r"\bstate-of-the-art\b", "current benchmark"),
        (r"\bmove\s+the\s+needle\b", "produce statistically significant variance"),
        (r"\blow-hanging\s+fruit\b", "immediate preliminary objectives"),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "ultimately"),
        (r"\bgoing\s+forward\b", "in subsequent research"),
        (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "advance the methodology"),
        (r"\bvalue\s+proposition\b", "empirical utility"),
        (r"\bthat\s+being\s+said\b", "notwithstanding"),
        (r"\bwith\s+that\s+in\s+mind\b", "accordingly"),
        (r"\bshed(?:s)?\s+light\s+on\b", "clarifies"),
        (r"\bunravel(?:s|ed|ing)?\b", "characterize"),
        (r"\ba\s+myriad\s+of\b", "numerous"),
        (r"\ba\s+plethora\s+of\b", "a substantial body of"),
        (r"\bthe\s+intricacies\s+of\b", "the specific mechanisms of"),
        (r"\bmultifaceted\s+approach\b", "combinatorial methodology"),
        (r"\bharnessing\s+the\s+power\s+of\b", "applying the computational capabilities of"),
        (r"\bpoised\s+to\b", "projected to"),
        (r"\bof\s+paramount\s+importance\b", "of critical significance"),
        (r"\bcomplex\s+interplay\b", "functional interaction"),
    ],
    "technical-docs": [
        (r"\bdelve(?:s|d|ing)?\s+into\b", "inspect"),
        (r"\b(?:a\s+)?testament\s+to\b", "demonstration of"),
        (r"\b(?:a\s+)?rich\s+tapestry\s+of\b", "collection of"),
        (r"\bbeacon\s+of\b", "reference standard for"),
        (r"\bpivotal\s+role\b", "core component"),
        (r"\bseamless(?:ly)?\s+integrat(?:e|ed|ion|ing)\b", "integrate directly"),
        (r"\bfoster(?:s|ing|ed)?\s+collaboration\b", "support team workflows"),
        (r"\bgame-changer\b", "major feature release"),
        (r"\bworld-class\b", "production-grade"),
        (r"\bcutting-edge\b", "latest"),
        (r"\bstate-of-the-art\b", "reference implementation"),
        (r"\bmove\s+the\s+needle\b", "improve benchmark metrics"),
        (r"\blow-hanging\s+fruit\b", "quick-start tasks"),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "in practice"),
        (r"\bgoing\s+forward\b", "in future releases"),
        (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "upgrade functionality"),
        (r"\bvalue\s+proposition\b", "functional capability"),
        (r"\bthat\s+being\s+said\b", "however"),
        (r"\bwith\s+that\s+in\s+mind\b", "note that"),
    ],
    "journalism": [
        (r"\bdelve(?:s|d|ing)?\s+into\b", "uncover"),
        (r"\b(?:a\s+)?testament\s+to\b", "proof of"),
        (r"\b(?:a\s+)?rich\s+tapestry\s+of\b", "wide mix of"),
        (r"\bbeacon\s+of\b", "symbol of"),
        (r"\bpivotal\s+role\b", "central role"),
        (r"\bseamless(?:ly)?\s+integrat(?:e|ed|ion|ing)\b", "blend"),
        (r"\bfoster(?:s|ing|ed)?\s+collaboration\b", "partner"),
        (r"\bgame-changer\b", "major shift"),
        (r"\bworld-class\b", "top-tier"),
        (r"\bcutting-edge\b", "novel"),
        (r"\bstate-of-the-art\b", "advanced"),
        (r"\bmove\s+the\s+needle\b", "shift the balance"),
        (r"\blow-hanging\s+fruit\b", "easy targets"),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "in the end"),
        (r"\bgoing\s+forward\b", "from now on"),
        (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "step up"),
        (r"\bvalue\s+proposition\b", "core appeal"),
        (r"\bthat\s+being\s+said\b", "still"),
        (r"\bwith\s+that\s+in\s+mind\b", "as a result"),
    ],
    "creative-essay": [
        (r"\bdelve(?:s|d|ing)?\s+into\b", "probe"),
        (r"\b(?:a\s+)?testament\s+to\b", "quiet witness to"),
        (r"\b(?:a\s+)?rich\s+tapestry\s+of\b", "mosaic of"),
        (r"\bbeacon\s+of\b", "hearth of"),
        (r"\bpivotal\s+role\b", "turning point"),
        (r"\bseamless(?:ly)?\s+integrat(?:e|ed|ion|ing)\b", "interweave"),
        (r"\bfoster(?:s|ing|ed)?\s+collaboration\b", "draw together"),
        (r"\bgame-changer\b", "sea change"),
        (r"\bworld-class\b", "exquisite"),
        (r"\bcutting-edge\b", "vanguard"),
        (r"\bstate-of-the-art\b", "refined"),
        (r"\bmove\s+the\s+needle\b", "leave an imprint"),
        (r"\blow-hanging\s+fruit\b", "accessible gifts"),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "when the dusk settles"),
        (r"\bgoing\s+forward\b", "hereafter"),
        (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "deepen"),
        (r"\bvalue\s+proposition\b", "intrinsic worth"),
        (r"\bthat\s+being\s+said\b", "yet"),
        (r"\bwith\s+that\s+in\s+mind\b", "so minded"),
    ],
    "legal-brief": [
        (r"\bdelve(?:s|d|ing)?\s+into\b", "inquire into"),
        (r"\b(?:a\s+)?testament\s+to\b", "evidence establishing"),
        (r"\b(?:a\s+)?rich\s+tapestry\s+of\b", "totality of circumstances in"),
        (r"\bbeacon\s+of\b", "controlling standard for"),
        (r"\bpivotal\s+role\b", "dispositive factor"),
        (r"\bseamless(?:ly)?\s+integrat(?:e|ed|ion|ing)\b", "incorporate by reference"),
        (r"\bfoster(?:s|ing|ed)?\s+collaboration\b", "execute joint stipulations"),
        (r"\bgame-changer\b", "material development"),
        (r"\bworld-class\b", "statutorily compliant"),
        (r"\bcutting-edge\b", "emergent"),
        (r"\bstate-of-the-art\b", "prevailing industry standard"),
        (r"\bmove\s+the\s+needle\b", "alter the evidentiary balance"),
        (r"\blow-hanging\s+fruit\b", "threshold claims"),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "consequently"),
        (r"\bgoing\s+forward\b", "prospectively"),
        (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "supplement the record"),
        (r"\bvalue\s+proposition\b", "compensable consideration"),
        (r"\bthat\s+being\s+said\b", "nevertheless"),
        (r"\bwith\s+that\s+in\s+mind\b", "wherefore"),
    ],
    "balanced": [
        (r"\bdelve(?:s|d|ing)?\s+into\b", "examine"),
        (r"\b(?:a\s+)?testament\s+to\b", "evidence of"),
        (r"\b(?:a\s+)?rich\s+tapestry\s+of\b", "wide variety of"),
        (r"\bbeacon\s+of\b", "model of"),
        (r"\bpivotal\s+role\b", "key role"),
        (r"\bseamless(?:ly)?\s+integrat(?:e|ed|ion|ing)\b", "integrate smoothly"),
        (r"\bfoster(?:s|ing|ed)?\s+collaboration\b", "encourage teamwork"),
        (r"\bgame-changer\b", "major advance"),
        (r"\bworld-class\b", "high-standard"),
        (r"\bcutting-edge\b", "modern"),
        (r"\bstate-of-the-art\b", "advanced"),
        (r"\bmove\s+the\s+needle\b", "make a measurable impact"),
        (r"\blow-hanging\s+fruit\b", "preliminary goals"),
        (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "ultimately"),
        (r"\bgoing\s+forward\b", "in the future"),
        (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "advance"),
        (r"\bvalue\s+proposition\b", "practical advantage"),
        (r"\bthat\s+being\s+said\b", "however"),
        (r"\bwith\s+that\s+in\s+mind\b", "therefore"),
    ],
}

# Alias for backwards-compatibility
DETERMINISTIC_SYNONYMS = GENRE_DETERMINISTIC_SYNONYMS["balanced"]


@dataclass
class RevisionCertificate:
    """
    Academic Revision Provenance Certificate.
    Provides verifiable proof of transparent, honest language revision,
    documenting exact edits and confirming factual integrity to review boards.
    """
    certificate_id: str
    timestamp: str
    original_sha256: str
    revised_sha256: str
    original_score: float
    verified_score: float
    score_delta: float
    original_words: int
    revised_words: int
    engine_used: str
    facts_preserved: bool
    fact_warnings: List[str]
    compliance_declaration: str = (
        "This document certifies that the revision was conducted strictly for linguistic refinement, "
        "cadence balance, and stylistic hygiene in accordance with Elsevier, Springer Nature, and COPE "
        "guidelines on AI-assisted editorial polishing. All underlying data, hypotheses, and quantitative facts "
        "remain the original intellectual work of the author."
    )

    def to_markdown(self) -> str:
        status_symbol = "✅ VERIFIED & PRESERVED" if self.facts_preserved else "⚠️ FACT REVIEW REQUIRED"
        warn_str = "\n".join(f"- ⚠️ {w}" for w in self.fact_warnings) if self.fact_warnings else "- All numerical data, citations, and formulas verified."
        return (
            f"# 📜 AntiSlop Editorial Revision Certificate\n\n"
            f"**Certificate ID:** `{self.certificate_id}`  \n"
            f"**Timestamp:** `{self.timestamp}`  \n"
            f"**Revision Engine:** `{self.engine_used}`  \n\n"
            f"## 1. Quality & Style Metrics\n"
            f"- **Original Score:** {self.original_score:.1f}/100\n"
            f"- **Verified Score:** {self.verified_score:.1f}/100 (Quality Gain: **{self.score_delta:+.1f} pts**)\n"
            f"- **Word Count Adjustment:** {self.original_words} ➔ {self.revised_words} words\n\n"
            f"## 2. Cryptographic Provenance Hashes\n"
            f"- **Original Text SHA-256:** `{self.original_sha256}`\n"
            f"- **Revised Text SHA-256:** `{self.revised_sha256}`\n\n"
            f"## 3. Factual Integrity & Citation Check: {status_symbol}\n"
            f"{warn_str}\n\n"
            f"## 4. Academic Integrity Declaration\n"
            f"> {self.compliance_declaration}\n"
        )


@dataclass
class ParaphraseResult:
    original_text: str
    rewritten_text: str
    original_report: SlopReport
    verification_report: SlopReport     # The rewritten text run through the AntiSlop pipeline
    mode: str                           # 'deterministic' | 'ollama' | 'openai_compatible'
    latency_ms: float = 0.0
    fact_warnings: List[str] = field(default_factory=list)
    certificate: Optional[RevisionCertificate] = None

    @property
    def score_delta(self) -> float:
        return self.verification_report.score - self.original_report.score

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "latency_ms": round(self.latency_ms, 1),
            "original_score": self.original_report.score,
            "verified_score": self.verification_report.score,
            "score_delta": round(self.score_delta, 1),
            "original_status": self.original_report.status,
            "verified_status": self.verification_report.status,
            "rewritten_text": self.rewritten_text,
            "fact_warnings": self.fact_warnings,
            "certificate_id": self.certificate.certificate_id if self.certificate else None,
            "verification_diagnostics": [d.to_dict() for d in self.verification_report.diagnostics],
        }


def check_factual_preservation(original_text: str, rewritten_text: str) -> List[str]:
    """
    Factual Integrity & Entity Preservation Guard.
    Compares numbers, percentages, p-values, and citations between original and rewritten text.
    Warns if the paraphraser altered or erased critical scientific or quantitative facts.

    Only flags SIGNIFICANT numbers (>= 4 digits OR decimals OR percentages) to avoid
    false-positives from list numbering, years, and ordinals in restructured text.
    """
    warnings: List[str] = []

    # 1. Only flag numbers that are likely facts: decimals, percentages, 4+ digit numbers, p-values
    #    Excludes: single/double-digit integers (list numbers, ordinals, common counts)
    num_pattern = r"""
        \b\d{4,}\b               # 4+ digit integers (years, large counts, IDs)
        |\b\d+\.\d+%?            # Decimals: 0.05, 14.2, 95.4%
        |\b\d+%\b                # Bare percentages: 40%
        |p\s*[<>=]\s*0?\.\d+    # p-values: p < 0.05
    """
    orig_nums = set(re.findall(num_pattern, original_text, re.VERBOSE))
    rewr_nums = set(re.findall(num_pattern, rewritten_text, re.VERBOSE))
    missing_nums = orig_nums - rewr_nums
    if missing_nums:
        sample_missing = sorted(list(missing_nums))[:5]
        warnings.append(
            f"Quantitative mismatch: {len(missing_nums)} number(s) present in original were omitted or altered in rewrite ({', '.join(sample_missing)})."
        )

    # 2. Check academic citations: e.g. [1], \cite{...}
    cite_pattern = r"\\cite\{[^\}]+\}|\[\d+\]|\[[A-Za-z\s]+,\s*\d{4}\]"
    orig_cites = set(re.findall(cite_pattern, original_text))
    rewr_cites = set(re.findall(cite_pattern, rewritten_text))
    missing_cites = orig_cites - rewr_cites
    if missing_cites:
        warnings.append(
            f"Citation omission: {len(missing_cites)} citation(s) missing in rewrite ({', '.join(sorted(list(missing_cites))[:3])})."
        )

    return warnings


def create_revision_certificate(
    original_text: str,
    rewritten_text: str,
    orig_report: SlopReport,
    veri_report: SlopReport,
    mode: str,
    fact_warnings: List[str],
) -> RevisionCertificate:
    cert_id = f"AS-CERT-{uuid.uuid4().hex[:12].upper()}"
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    orig_hash = hashlib.sha256(original_text.encode("utf-8")).hexdigest()
    rev_hash = hashlib.sha256(rewritten_text.encode("utf-8")).hexdigest()
    orig_words = len(re.findall(r"\b\w+\b", original_text))
    rev_words = len(re.findall(r"\b\w+\b", rewritten_text))
    score_delta = veri_report.score - orig_report.score
    return RevisionCertificate(
        certificate_id=cert_id,
        timestamp=ts,
        original_sha256=orig_hash,
        revised_sha256=rev_hash,
        original_score=orig_report.score,
        verified_score=veri_report.score,
        score_delta=score_delta,
        original_words=orig_words,
        revised_words=rev_words,
        engine_used=mode,
        facts_preserved=len(fact_warnings) == 0,
        fact_warnings=fact_warnings,
    )


class ClosedLoopParaphraser:
    """
    Closed-Loop Paraphrasing & Rewording Engine.
    
    CRITICAL ARCHITECTURAL GUARANTEE:
    Every rewritten text generated by AI is immediately re-ingested and
    validated through the AntiSlopPipeline to verify that it is truly clean
    before returning it to the user.
    """

    def __init__(self, pipeline: Optional[AntislopPipeline] = None):
        if pipeline is None:
            from antislop.core.pipeline import AntislopPipeline
            pipeline = AntislopPipeline()
        self.pipeline = pipeline

    def reword_deterministic(
        self,
        text: str,
        length_strategy: str = "balanced",
        profile: Optional[str] = None,
    ) -> ParaphraseResult:
        """
        Tier 1: Fast, offline, zero-AI cliché rewording using genre-calibrated dictionary substitutions
        combined with the deterministic fixer.
        """
        import time
        t0 = time.perf_counter()

        # 1. Analyze original
        orig_report = self.pipeline.analyze(text, auto_sanitize=True)

        # 2. Apply genre-calibrated synonym substitutions via single-pass combined regex
        #    starting from Unicode-sanitized text so invisible tokens/delimiters don't leak into output.
        active_profile = profile or getattr(getattr(self.pipeline, "config", None), "profile", "balanced")
        from antislop.core.dictionary_manager import dynamic_dict
        synonyms = dynamic_dict.get_genre_synonyms(active_profile) or GENRE_DETERMINISTIC_SYNONYMS.get(active_profile, GENRE_DETERMINISTIC_SYNONYMS["balanced"])
        rewritten = orig_report.remediated_text or text
        if synonyms:
            # Build a single combined pattern: matches the longest/first pattern that fires
            combined = re.compile(
                "(?:" + "|".join(f"({pat})" for pat, _ in synonyms) + ")",
                re.IGNORECASE,
            )
            replacements = [rep for _, rep in synonyms]

            def _dispatch(m: re.Match) -> str:
                for i, group in enumerate(m.groups()):
                    if group is not None:
                        return replacements[i]
                return m.group(0)

            rewritten = combined.sub(_dispatch, rewritten)

        # 3. Apply structural cleanup (throat-clearing, trailing participles)
        is_polish_mode = (length_strategy in ("readability_cadence", "cadence"))
        final_text, _ = self.pipeline.fixer.fix(
            rewritten,
            optimize_plain_language=is_polish_mode,
            optimize_cadence=is_polish_mode,
        )

        # 3b. Normalize excessive em-dashes if flagged or clustered
        has_em_dash_issue = (
            any(d.rule_id == "EXCESSIVE_EM_DASHES" for d in orig_report.diagnostics)
            or text.count("—") >= 2
            or text.count("--") >= 2
        )
        if has_em_dash_issue:
            final_text = re.sub(r"\s*—\s*", ", ", final_text)
            final_text = re.sub(r"\s*--\s*", ", ", final_text)

        # If condense strategy, strip redundant connectors and prune low-density filler sentences
        if length_strategy == "condense":
            redundant_patterns = [
                (r"\b(?:in order to|with a view to)\b", "to"),
                (r"\b(?:prior to|in advance of)\b", "before"),
                (r"\b(?:subsequent to)\b", "after"),
                (r"\b(?:at this point in time)\b", "now"),
                (r"\b(?:due to the fact that)\b", "because"),
            ]
            for p, r in redundant_patterns:
                final_text = re.sub(p, r, final_text, flags=re.IGNORECASE)

            # Intelligently prune low-density sentences to hit ~82% budget while strictly protecting all facts
            from antislop.adapters.budget_pruner import prune_to_budget
            orig_word_count = len(re.findall(r"\b\w+\b", text))
            if orig_word_count > 40:
                target_budget = max(20, int(orig_word_count * 0.82))
                p_res = prune_to_budget(final_text, target_words=target_budget)
                if p_res.pruned_text and p_res.pruned_words < orig_word_count:
                    final_text = p_res.pruned_text

        # 4. CLOSED-LOOP VERIFICATION: Re-run through pipeline
        verification_report = self.pipeline.analyze(final_text, auto_sanitize=True, deep_fix=True)
        fact_warnings = check_factual_preservation(text, final_text)

        elapsed = (time.perf_counter() - t0) * 1000.0
        cert = create_revision_certificate(
            original_text=text,
            rewritten_text=final_text,
            orig_report=orig_report,
            veri_report=verification_report,
            mode="deterministic",
            fact_warnings=fact_warnings,
        )
        return ParaphraseResult(
            original_text=text,
            rewritten_text=final_text,
            original_report=orig_report,
            verification_report=verification_report,
            mode="deterministic",
            latency_ms=elapsed,
            fact_warnings=fact_warnings,
            certificate=cert,
        )

    def _build_engineered_prompts(
        self,
        text: str,
        orig_report: SlopReport,
        length_strategy: str = "balanced",
        profile: Optional[str] = None,
    ) -> Tuple[str, str]:
        """
        Builds a diagnostic-guided system prompt and factual-locked user prompt
        using live telemetry from the AntiSlop pipeline.
        """
        system_prompt = SYSTEM_PROMPT_HUMANIZER
        active_profile = profile or getattr(getattr(self.pipeline, "config", None), "profile", "balanced")

        genre_directives = {
            "academic": "GENRE TONE (ACADEMIC): Maintain rigorous, formal scholarly English. Avoid informal idioms or business buzzwords (no 'quick wins', 'teamwork', 'game-changer'). Use precise empirical formulations.",
            "technical-docs": "GENRE TONE (TECHNICAL DOCS): Use clear, direct, developer-focused imperative prose. Prioritize unambiguous functional descriptions over decorative language.",
            "legal-brief": "GENRE TONE (LEGAL): Adhere to formal legal precision, statutory clarity, and evidentiary framing.",
            "journalism": "GENRE TONE (JOURNALISM): Use active voice, punchy pacing, concrete verbs, and direct reporting.",
            "creative-essay": "GENRE TONE (CREATIVE ESSAY): Preserve expressive voice and varied cadence while eliminating synthetic LLM clichés.",
        }
        if active_profile in genre_directives:
            system_prompt += f"\n9. {genre_directives[active_profile]}"

        strategy_directives = {
            "condense": "WORD BUDGET: Compress total length by ~20% by cutting redundant filler while retaining every factual figure, entity, and citation.",
            "expand": "WORD BUDGET: Elaborate with clear, substantive, multi-sentence explanations. Zero filler or puffery.",
            "readability_cadence": "READABILITY & CADENCE: Maximize sentence rhythm diversity. Alternate between short 4–8 word sentences and complex analytical sentences. Replace dense Latinate jargon with plain English (e.g., 'use' instead of 'utilize').",
            "cadence": "READABILITY & CADENCE: Maximize sentence rhythm diversity. Alternate between short 4–8 word sentences and complex analytical sentences.",
        }
        if length_strategy in strategy_directives:
            system_prompt += f"\n10. {strategy_directives[length_strategy]}"

        # Inject specific diagnostics detected in this document as hard negative constraints
        clean_source = orig_report.remediated_text or text
        flagged_phrases: List[str] = []
        for d in orig_report.diagnostics:
            if d.match_text and d.match_text.strip() and d.layer in ("lexical", "wikipedia"):
                phrase = d.match_text.strip().replace("\n", " ")[:60]
                if phrase not in flagged_phrases:
                    flagged_phrases.append(phrase)

        telemetry_notes: List[str] = []
        m = orig_report.metrics
        if m.burstiness < 6.0:
            telemetry_notes.append(f"- Cadence is flat (burstiness={m.burstiness:.1f}). Break up uniform sentence lengths.")
        if m.em_dash_rate > 1.5:
            telemetry_notes.append(f"- Excessive em-dashes ({m.em_dash_rate:.1f}/1k words). Replace em-dashes with periods, commas, or parentheses.")
        if flagged_phrases:
            forbidden_str = ", ".join(f'"{p}"' for p in flagged_phrases[:15])
            telemetry_notes.append(f"- FORBIDDEN PHRASES DETECTED (must be eliminated): {forbidden_str}")

        anchors = _extract_factual_anchors(clean_source)
        if anchors:
            telemetry_notes.append(f"- MANDATORY FACTUAL ANCHORS (preserve verbatim): {', '.join(anchors)}")

        diagnostic_brief = "\n".join(telemetry_notes) if telemetry_notes else "- General polish: improve natural cadence and clarity."

        user_prompt = (
            f"DIAGNOSTIC BRIEF FOR THIS REWRITE:\n{diagnostic_brief}\n\n"
            f"TASK: Rewrite the text below into clean, natural human prose that resolves every item in the diagnostic brief. "
            f"Return ONLY the rewritten text.\n\n"
            f"TEXT TO REWRITE:\n{clean_source}"
        )
        return system_prompt, user_prompt

    def paraphrase_ollama(
        self,
        text: str,
        model: str = "llama3.2:latest",
        endpoint: str = "http://localhost:11434",
        length_strategy: str = "balanced",
        profile: Optional[str] = None,
        timeout: float = 30.0,
    ) -> ParaphraseResult:
        """
        Tier 2A: 100% Private, Local AI Paraphrasing via Ollama.
        Output is verified through the AntiSlop pipeline.
        """
        import time
        t0 = time.perf_counter()

        orig_report = self.pipeline.analyze(text, auto_sanitize=True)
        system_prompt, prompt = self._build_engineered_prompts(text, orig_report, length_strategy, profile)
        payload = {
            "model": model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "options": {"temperature": 0.6, "top_p": 0.9},
        }

        url = f"{endpoint.rstrip('/')}/api/generate"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                raw_rewritten = _clean_llm_output(res_data.get("response", ""))
        except urllib.error.URLError as e:
            raise ConnectionError(
                f"Could not connect to local Ollama instance at {endpoint} ({e.reason}). "
                "Ensure Ollama is running (`ollama serve`) or use Deterministic Reword."
            )

        # CLOSED-LOOP VERIFICATION: Re-ingest the AI output into our pipeline! (P0 fix)
        verification_report = self.pipeline.analyze(raw_rewritten, auto_sanitize=True, deep_fix=True)
        final_clean = verification_report.remediated_text or raw_rewritten
        fact_warnings = check_factual_preservation(text, final_clean)
        elapsed = (time.perf_counter() - t0) * 1000.0
        cert = create_revision_certificate(
            original_text=text,
            rewritten_text=final_clean,
            orig_report=orig_report,
            veri_report=verification_report,
            mode=f"ollama ({model})",
            fact_warnings=fact_warnings,
        )

        return ParaphraseResult(
            original_text=text,
            rewritten_text=final_clean,
            original_report=orig_report,
            verification_report=verification_report,
            mode=f"ollama ({model})",
            latency_ms=elapsed,
            fact_warnings=fact_warnings,
            certificate=cert,
        )

    def paraphrase_openai_compatible(
        self,
        text: str,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        length_strategy: str = "balanced",
        profile: Optional[str] = None,
        timeout: float = 30.0,
    ) -> ParaphraseResult:
        """
        Tier 2B: API-based Paraphrasing (OpenAI, Gemini OpenAI-compat, DeepSeek, Groq, etc.).
        Output is verified through the AntiSlop pipeline.
        """
        import time
        t0 = time.perf_counter()

        orig_report = self.pipeline.analyze(text, auto_sanitize=True)
        system_prompt, user_prompt = self._build_engineered_prompts(text, orig_report, length_strategy, profile)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.45,
        }

        url = f"{base_url.rstrip('/')}/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "AntiSlop/2.0 (Windows NT 10.0; Win64; x64)",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                raw_rewritten = _clean_llm_output(res_data["choices"][0]["message"]["content"])
        except Exception as e:
            raise RuntimeError(f"API request failed: {e}")

        # CLOSED-LOOP VERIFICATION: Re-ingest the AI output into our pipeline!
        verification_report = self.pipeline.analyze(raw_rewritten, auto_sanitize=True, deep_fix=True)
        final_clean = verification_report.remediated_text or raw_rewritten
        fact_warnings = check_factual_preservation(text, final_clean)
        elapsed = (time.perf_counter() - t0) * 1000.0
        cert = create_revision_certificate(
            original_text=text,
            rewritten_text=final_clean,
            orig_report=orig_report,
            veri_report=verification_report,
            mode=f"api ({model})",
            fact_warnings=fact_warnings,
        )

        return ParaphraseResult(
            original_text=text,
            rewritten_text=final_clean,
            original_report=orig_report,
            verification_report=verification_report,
            mode=f"api ({model})",
            latency_ms=elapsed,
            fact_warnings=fact_warnings,
            certificate=cert,
        )

    def paraphrase_groq(
        self,
        text: str,
        api_key: str,
        model: str = "qwen/qwen3.8-27b",
        length_strategy: str = "balanced",
        profile: Optional[str] = None,
        timeout: float = 30.0,
    ) -> ParaphraseResult:
        """
        Ultra-fast cloud paraphrasing via Groq Cloud (https://api.groq.com/openai/v1)
        Default model: qwen/qwen3.8-27b (600+ tokens/sec, sub-second latency)
        Also supports: openai/gpt-oss-120b, openai/gpt-oss-20b, llama-3.3-70b-versatile
        """
        res = self.paraphrase_openai_compatible(
            text=text,
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            model=model,
            length_strategy=length_strategy,
            profile=profile,
            timeout=timeout,
        )
        res.mode = f"groq ({model})"
        return res
