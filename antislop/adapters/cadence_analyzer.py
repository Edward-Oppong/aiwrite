"""
cadence_analyzer.py — Sentence Rhythm & Monotony Inspector
==========================================================
Analyzes sentence length distributions across a document to detect
"robotic rhythm zones" — runs of consecutive sentences with virtually
identical word counts, a hallmark tell of synthetic language generation.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class CadenceResult:
    sentences: List[str]
    sentence_lengths: List[int]
    robotic_zones: List[Tuple[int, int]]  # (start_index, end_index) 0-indexed
    mean_length: float
    std_dev: float
    variance_rating: str  # "Dynamic Rhythm (Human)", "Moderate Rhythm", "Robotic Monotony"


def analyze_sentence_cadence(text: str, tolerance: int = 2, min_run: int = 3) -> CadenceResult:
    """
    Deconstructs text into sentence-level metrics and identifies robotic zones.
    Excludes bibliography/reference lists from prose cadence and protects
    academic abbreviations (et al., Fig., e.g., i.e., author initials).
    
    Parameters:
    -----------
    text: Input prose text.
    tolerance: Maximum word-count variance between consecutive sentences to be considered flat.
    min_run: Minimum number of consecutive flat sentences required to flag a robotic zone.
    """
    # 1. Exclude bibliography / references section from prose cadence evaluation
    parts = re.split(r"(?mi)^[#*_\s]*(?:\d+[\.\)]\s*)?(?:References|Bibliography|Works Cited|Literature Cited)\b.*$", text, maxsplit=1)
    prose_text = parts[0] if parts[0].strip() else text

    # 2. Strip non-prose Markdown artifacts (embedded images, HTML comments, URLs)
    t = re.sub(r"<!--[\s\S]*?-->", "", prose_text)
    t = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", t)
    t = re.sub(r"https?://[^\s<>\"')]+", "", t)

    # 3. Mask abbreviations so periods do not split sentences
    t = re.sub(r"\b(et\s+al|Fig|e\.g|i\.e|vs|Dr|Prof|n\.d|Vol|pp|No|approx)\.", r"\1<DOT>", t, flags=re.IGNORECASE)
    # Mask single-letter author initials: e.g. "Smith, J. D."
    t = re.sub(r"\b([A-Z])\.", r"\1<DOT>", t)
    # Mask decimal numbers: e.g. "p < 0.05", "14.2"
    t = re.sub(r"(\d+)\.(\d+)", r"\1<DOT>\2", t)

    # 4. Split on sentence boundaries
    raw_sentences = [
        s.strip().replace("<DOT>", ".")
        for s in re.split(r"(?<=[.!?])\s+", t)
        if s.strip()
    ]
    
    sentences: List[str] = []
    lengths: List[int] = []

    for s in raw_sentences:
        words = re.findall(r"\b\w+\b", s)
        # Exclude single/double-word isolated labels, but keep punchy short sentences (>= 3 words)
        if len(words) >= 3:
            sentences.append(s)
            lengths.append(len(words))

    if not lengths or len(lengths) < 3:
        return CadenceResult(sentences, lengths, [], 0.0, 0.0, "Sample Too Small (< 3 sentences)")

    mean_length = sum(lengths) / len(lengths)
    variance = sum((l - mean_length) ** 2 for l in lengths) / len(lengths)
    std_dev = math.sqrt(variance)

    # Detect robotic zones: sequences where |len[i] - len[i+1]| <= tolerance for min_run consecutive sentences
    robotic_zones: List[Tuple[int, int]] = []
    current_run_start = 0
    current_run_len = 1

    for i in range(1, len(lengths)):
        diff = abs(lengths[i] - lengths[i - 1])
        if diff <= tolerance:
            current_run_len += 1
        else:
            if current_run_len >= min_run:
                robotic_zones.append((current_run_start, i - 1))
            current_run_start = i
            current_run_len = 1

    if current_run_len >= min_run:
        robotic_zones.append((current_run_start, len(lengths) - 1))

    # Determine rhythm quality rating based on StdDev (primary) and robotic zone count (secondary).
    # A high StdDev indicates naturally varied prose even if a few consecutive-length clusters exist —
    # those clusters may simply reflect a methodical paragraph style rather than AI monotony.
    n_zones = len(robotic_zones)
    if std_dev >= 8.0 and n_zones <= 2:
        variance_rating = "Dynamic Rhythm (Human-like)"
    elif std_dev >= 6.0 and n_zones <= 4:
        variance_rating = "Moderate Rhythm"
    elif std_dev >= 4.5:
        variance_rating = "Moderate Rhythm"
    else:
        variance_rating = "Robotic Monotony (Machine-like)"

    return CadenceResult(
        sentences=sentences,
        sentence_lengths=lengths,
        robotic_zones=robotic_zones,
        mean_length=mean_length,
        std_dev=std_dev,
        variance_rating=variance_rating,
    )
