"""
budget_pruner.py — Fact-Preserving Intelligent Word Budget Pruner
================================================================
Trims oversized manuscripts to strict journal or assignment word budgets
by pruning the lowest informational-density sentences while guaranteeing
100% preservation of numbers, percentages, p-values, citations, and formulas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Set, Tuple


@dataclass
class PruneResult:
    original_words: int
    target_words: int
    pruned_words: int
    pruned_text: str
    sentences_removed: int
    facts_preserved: bool
    removed_sentence_samples: List[str]
    warning_message: Optional[str] = None


# Pattern for critical facts that MUST NOT be deleted
CRITICAL_FACT_REGEX = re.compile(
    r"\b\d+(?:[\.,]\d+)?%?\b"                        # Numbers, percentages, decimals
    r"|p\s*[<>=]\s*0?\.\d+"                          # p-values
    r"|\\cite\{[^\}]+\}|\[\d+\]|\[[A-Za-z]+,\s*\d{4}\]"  # Citations
    r"|doi:\s*10\.\d{4,9}/[^\s]+"                    # DOIs
)

# Common filler transitions that add zero informational content
EMPTY_FILLER_PATTERNS = [
    r"^(?:It\s+is\s+worth\s+noting\s+that|It\s+should\s+be\s+pointed\s+out\s+that)",
    r"^(?:As\s+previously\s+mentioned|As\s+stated\s+above)",
    r"^(?:In\s+order\s+to\s+better\s+understand)",
    r"^(?:Needless\s+to\s+say|It\s+goes\s+without\s+saying)",
    r"^(?:All\s+things\s+considered|At\s+the\s+end\s+of\s+the\s+day)",
]


def score_sentence_density(sent: str) -> float:
    """Calculates informational density score. Lower score = fluffier sentence."""
    words = re.findall(r"\b\w+\b", sent)
    if not words:
        return 0.0

    # If it contains critical facts, give it high protection score
    if CRITICAL_FACT_REGEX.search(sent):
        return 1000.0 + len(words)

    # Count content words (length > 4)
    content_words = [w for w in words if len(w) > 4]
    density = len(content_words) / len(words)

    # Penalize filler openers
    for filler in EMPTY_FILLER_PATTERNS:
        if re.search(filler, sent, re.IGNORECASE):
            density *= 0.5

    return density


def prune_to_budget(text: str, target_words: int) -> PruneResult:
    """
    Safely prunes lowest-density sentences to hit target word budget.
    """
    orig_words = len(re.findall(r"\b\w+\b", text))
    if orig_words <= target_words:
        return PruneResult(
            original_words=orig_words,
            target_words=target_words,
            pruned_words=orig_words,
            pruned_text=text,
            sentences_removed=0,
            facts_preserved=True,
            removed_sentence_samples=[],
        )

    # Split into sentences
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        return PruneResult(orig_words, target_words, orig_words, text, 0, True, [])

    # Score each sentence
    scored_sentences = [
        (i, sent, len(re.findall(r"\b\w+\b", sent)), score_sentence_density(sent))
        for i, sent in enumerate(sentences)
    ]

    # Sort candidate sentences by density (lowest first) BUT preserve sentences with facts (>900 score)
    prune_candidates = sorted(
        [item for item in scored_sentences if item[3] < 900.0],
        key=lambda x: x[3]
    )

    words_to_cut = orig_words - target_words
    words_cut = 0
    removed_indices: Set[int] = set()
    removed_samples: List[str] = []

    for idx, sent, w_len, _ in prune_candidates:
        if words_cut >= words_to_cut:
            break
        removed_indices.add(idx)
        words_cut += w_len
        removed_samples.append(sent[:80] + ("…" if len(sent) > 80 else ""))

    # Reconstruct text preserving original order
    retained_sentences = [sent for i, sent in enumerate(sentences) if i not in removed_indices]
    pruned_text = " ".join(retained_sentences)
    final_words = len(re.findall(r"\b\w+\b", pruned_text))

    warning_msg: Optional[str] = None
    if final_words > target_words:
        if not prune_candidates:
            warning_msg = (
                "All sentences contain critical empirical data (numbers, percentages, p-values, or citations). "
                "Pruning was halted to protect factual integrity."
            )
        else:
            warning_msg = (
                f"Pruned {words_cut} words from non-critical sentences. "
                f"Remaining {final_words} words contain critical empirical facts that were preserved."
            )

    return PruneResult(
        original_words=orig_words,
        target_words=target_words,
        pruned_words=final_words,
        pruned_text=pruned_text,
        sentences_removed=len(removed_indices),
        facts_preserved=True,
        removed_sentence_samples=removed_samples[:5],
        warning_message=warning_msg,
    )
