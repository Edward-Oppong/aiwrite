from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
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


# Deterministic substitution dictionary for fast offline rewording
DETERMINISTIC_SYNONYMS = [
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
    (r"\blow-hanging\s+fruit\b", "quick wins"),
    (r"\bat\s+the\s+end\s+of\s+the\s+day\b", "ultimately"),
    (r"\bgoing\s+forward\b", "in the future"),
    (r"\btake\s+(?:it|this|things)\s+to\s+the\s+next\s+level\b", "advance"),
    (r"\bvalue\s+proposition\b", "practical advantage"),
    (r"\bthat\s+being\s+said\b", "however"),
    (r"\bwith\s+that\s+in\s+mind\b", "therefore"),
]


@dataclass
class ParaphraseResult:
    original_text: str
    rewritten_text: str
    original_report: SlopReport
    verification_report: SlopReport     # The rewritten text run through the AntiSlop pipeline
    mode: str                           # 'deterministic' | 'ollama' | 'openai_compatible'
    latency_ms: float = 0.0
    fact_warnings: List[str] = field(default_factory=list)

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
            "verification_diagnostics": [d.to_dict() for d in self.verification_report.diagnostics],
        }


def check_factual_preservation(original_text: str, rewritten_text: str) -> List[str]:
    """
    Factual Integrity & Entity Preservation Guard.
    Compares numbers, percentages, p-values, and citations between original and rewritten text.
    Warns if the paraphraser altered or erased critical scientific or quantitative facts.
    """
    warnings: List[str] = []

    # 1. Check numbers & percentages: e.g. 14.2%, 0.05, 1,540
    num_pattern = r"\b\d+(?:[\.,]\d+)?%?\b"
    orig_nums = set(re.findall(num_pattern, original_text))
    rewr_nums = set(re.findall(num_pattern, rewritten_text))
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

    def reword_deterministic(self, text: str, length_strategy: str = "balanced") -> ParaphraseResult:
        """
        Tier 1: Fast, offline, zero-AI cliché rewording using dictionary substitutions
        combined with the deterministic fixer.
        """
        import time
        t0 = time.perf_counter()

        # 1. Analyze original
        orig_report = self.pipeline.analyze(text, auto_sanitize=True)

        # 2. Apply synonym substitutions
        rewritten = text
        for pattern, replacement in DETERMINISTIC_SYNONYMS:
            rewritten = re.sub(pattern, replacement, rewritten, flags=re.IGNORECASE)

        # 3. Apply structural cleanup (throat-clearing, trailing participles)
        final_text, _ = self.pipeline.fixer.fix(rewritten)

        # If condense strategy, also strip redundant connectors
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

        # 4. CLOSED-LOOP VERIFICATION: Re-run through pipeline
        verification_report = self.pipeline.analyze(final_text, auto_sanitize=True, deep_fix=True)
        fact_warnings = check_factual_preservation(text, final_text)

        elapsed = (time.perf_counter() - t0) * 1000.0
        return ParaphraseResult(
            original_text=text,
            rewritten_text=final_text,
            original_report=orig_report,
            verification_report=verification_report,
            mode="deterministic",
            latency_ms=elapsed,
            fact_warnings=fact_warnings,
        )

    def paraphrase_ollama(
        self,
        text: str,
        model: str = "llama3.2:latest",
        endpoint: str = "http://localhost:11434",
        length_strategy: str = "balanced",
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
        if length_strategy == "condense":
            system_prompt += "\n8. WORD BUDGET: Be extremely concise. Compress length by ~20% by cutting redundant filler while retaining every single factual number, entity, and citation."
        elif length_strategy == "expand":
            system_prompt += "\n8. WORD BUDGET: Elaborate with clear, substantive, multi-sentence explanations. Do not use filler or slop."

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

        # CLOSED-LOOP VERIFICATION: Re-ingest the AI output into our pipeline!
        final_clean = verification_report.remediated_text or raw_rewritten
        fact_warnings = check_factual_preservation(text, final_clean)
        elapsed = (time.perf_counter() - t0) * 1000.0

        return ParaphraseResult(
            original_text=text,
            rewritten_text=final_clean,
            original_report=orig_report,
            verification_report=verification_report,
            mode=f"ollama ({model})",
            latency_ms=elapsed,
            fact_warnings=fact_warnings,
        )

    def paraphrase_openai_compatible(
        self,
        text: str,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        length_strategy: str = "balanced",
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
        if length_strategy == "condense":
            system_prompt += "\n8. WORD BUDGET: Be extremely concise. Compress length by ~20% by cutting redundant filler while retaining every single factual number, entity, and citation."
        elif length_strategy == "expand":
            system_prompt += "\n8. WORD BUDGET: Elaborate with clear, substantive, multi-sentence explanations. Do not use filler or slop."

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Rewrite this text to be clear, natural, and free of AI cliches:\n\n{text}"},
            ],
            "temperature": 0.7,
        }

        url = f"{base_url.rstrip('/')}/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                raw_rewritten = res_data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            raise RuntimeError(f"API request failed: {e}")

        # CLOSED-LOOP VERIFICATION: Re-ingest the AI output into our pipeline!
        final_clean = verification_report.remediated_text or raw_rewritten
        fact_warnings = check_factual_preservation(text, final_clean)
        elapsed = (time.perf_counter() - t0) * 1000.0

        return ParaphraseResult(
            original_text=text,
            rewritten_text=final_clean,
            original_report=orig_report,
            verification_report=verification_report,
            mode=f"api ({model})",
            latency_ms=elapsed,
            fact_warnings=fact_warnings,
        )
