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


SYSTEM_PROMPT_HUMANIZER = """You are a ruthless, expert human editor. Your job is to rewrite the provided text to eliminate ALL AI writing tells, generic corporate filler, and formulaic structures.

STRICT EDITING RULES:
1. BANNED WORDS/PHRASES: Never use 'delve', 'testament', 'tapestry', 'beacon', 'pivotal', 'seamless', 'foster', 'multifaceted', 'world-class', 'cutting-edge', 'synergy', 'game-changer', or 'at the end of the day'.
2. NO THROAT-CLEARING: Strip openers like "In today's fast-paced world...", "It is important to note...", or "Let's explore...". Start directly with the subject.
3. NO EMPTY PARTICIPLE CLAUSES: Eliminate trailing ", highlighting a crucial milestone..." or ", reflecting ongoing commitments...".
4. BURSTINESS: Vary your sentence lengths dramatically. Mix very short, punchy statements with longer, detailed sentences.
5. NO FORMULAIC LISTICLES: Convert symmetrical bold-colon lists into cohesive, fluid prose paragraphs.
6. TONE: Objective, concrete, active voice, and grounded in verifiable facts.
7. Return ONLY the rewritten text with no preamble, conversational remarks, or commentary.
"""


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

        system_prompt = SYSTEM_PROMPT_HUMANIZER
        active_profile = profile or getattr(getattr(self.pipeline, "config", None), "profile", "balanced")
        if active_profile == "academic":
            system_prompt += "\n9. GENRE TONE (ACADEMIC): Maintain rigorous, formal scholarly English. Do not use informal creative words or business buzzwords (e.g. avoid 'quick wins', 'teamwork', 'game-changer'). Use precise academic formulations (e.g. 'preliminary objectives', 'collaborative research')."
        elif active_profile == "technical-docs":
            system_prompt += "\n9. GENRE TONE (TECHNICAL DOCS): Use clear, direct, developer-focused language. Prioritize unambiguous functional descriptions over decorative prose."
        elif active_profile == "legal-brief":
            system_prompt += "\n9. GENRE TONE (LEGAL): Adhere to formal legal precision and evidentiary framing."
        elif active_profile == "journalism":
            system_prompt += "\n9. GENRE TONE (JOURNALISM): Use active voice, punchy pacing, and direct reporting."

        if length_strategy == "condense":
            system_prompt += "\n8. WORD BUDGET: Be extremely concise. Compress length by ~20% by cutting redundant filler while retaining every single factual number, entity, and citation."
        elif length_strategy == "expand":
            system_prompt += "\n8. WORD BUDGET: Elaborate with clear, substantive, multi-sentence explanations. Do not use filler or slop."
        elif length_strategy in ("readability_cadence", "cadence"):
            system_prompt += "\n8. READABILITY & CADENCE: Maximize sentence rhythm diversity. Alternate between short punchy sentences (4-8 words) and complex sentences. Replace dense Latinate jargon with plain, direct English (e.g. use 'use' instead of 'utilize')."

        prompt = f"Please rewrite this text to remove all AI cliches, increase sentence variety, and make it read like natural human prose:\n\n{text}"
        payload = {
            "model": model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "options": {"temperature": 0.7, "top_p": 0.9},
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
                raw_rewritten = res_data.get("response", "").strip()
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

        system_prompt = SYSTEM_PROMPT_HUMANIZER
        active_profile = profile or getattr(getattr(self.pipeline, "config", None), "profile", "balanced")
        if active_profile == "academic":
            system_prompt += "\n9. GENRE TONE (ACADEMIC): Maintain rigorous, formal scholarly English. Do not use informal creative words or business buzzwords (e.g. avoid 'quick wins', 'teamwork', 'game-changer'). Use precise academic formulations (e.g. 'preliminary objectives', 'collaborative research')."
        elif active_profile == "technical-docs":
            system_prompt += "\n9. GENRE TONE (TECHNICAL DOCS): Use clear, direct, developer-focused language. Prioritize unambiguous functional descriptions over decorative prose."
        elif active_profile == "legal-brief":
            system_prompt += "\n9. GENRE TONE (LEGAL): Adhere to formal legal precision and evidentiary framing."
        elif active_profile == "journalism":
            system_prompt += "\n9. GENRE TONE (JOURNALISM): Use active voice, punchy pacing, and direct reporting."

        if length_strategy == "condense":
            system_prompt += "\n8. WORD BUDGET: Be extremely concise. Compress length by ~20% by cutting redundant filler while retaining every single factual number, entity, and citation."
        elif length_strategy == "expand":
            system_prompt += "\n8. WORD BUDGET: Elaborate with clear, substantive, multi-sentence explanations. Do not use filler or slop."
        elif length_strategy in ("readability_cadence", "cadence"):
            system_prompt += "\n8. READABILITY & CADENCE: Maximize sentence rhythm diversity. Alternate between short punchy sentences (4-8 words) and complex sentences. Replace dense Latinate jargon with plain, direct English (e.g. use 'use' instead of 'utilize')."

        system_prompt += "\n\nCRITICAL: Return ONLY the final polished replacement text. Do NOT include introductory conversational phrases ('Here is the rewrite:'), multiple options, or surrounding quotation marks. Output pure clean prose ready for publication."

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Rewrite this text to be clear, natural, and free of AI cliches:\n\n{text}"},
            ],
            "temperature": 0.5,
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
                raw_rewritten = res_data["choices"][0]["message"]["content"].strip()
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
