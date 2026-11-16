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
    
    Parameters:
    -----------
    text: Input prose text.
    tolerance: Maximum word-count variance between consecutive sentences to be considered flat.
    min_run: Minimum number of consecutive flat sentences required to flag a robotic zone.
    """
    # Robust sentence boundary splitter
    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    
    sentences: List[str] = []
    lengths: List[int] = []

    for s in raw_sentences:
        words = re.findall(r"\b\w+\b", s)
        if len(words) >= 2:  # Ignore isolated symbols
            sentences.append(s)
            lengths.append(len(words))

    if not lengths:
        return CadenceResult([], [], [], 0.0, 0.0, "Insufficient Text")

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

    # Determine rhythm quality rating
    if std_dev >= 8.0 and not robotic_zones:
        variance_rating = "Dynamic Rhythm (Human-like)"
    elif std_dev >= 5.0 and len(robotic_zones) <= 1:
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
