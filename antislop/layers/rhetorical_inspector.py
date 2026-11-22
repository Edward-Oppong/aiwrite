"""
rhetorical_inspector.py — Advanced Zero-LLM Rhetorical & Structural Diagnostics
=============================================================================
Provides deterministic, dependency-free linguistic diagnostics:
1. Nominalization ("Zombie Noun") Detector & Active Verb Pruner
2. Passive Voice & Agentless Construction Inspector
3. Sentence Opener Variety ("Anaphora / Opener Rut") Analyzer
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


# ── 1. Nominalization ("Zombie Nouns") Patterns ──────────────────────────────
# Latinate noun endings (-tion, -ment, -ence, -ance, -ity) paired with weak dummy verbs
# e.g., "conduct an investigation of" -> "investigate", "make an assumption" -> "assume"

COMMON_NOMINALIZATIONS: List[Tuple[re.Pattern, str, str]] = [
    (re.compile(r"\b(?:conduct(?:s|ed|ing)?|undertak(?:e|es|ing|en)|carr(?:y|ies|ied|ying)\s+out)\s+(?:an?\s+)?investigation\s+(?:of|into)\b", re.IGNORECASE), "investigate", "Replace heavy nominalization 'conduct an investigation of' with active verb 'investigate'."),
    (re.compile(r"\b(?:the\s+)?investigation\s+(?:was|were|is|are)\s+conducted\s+(?:by)?\b", re.IGNORECASE), "investigate", "Replace passive nominalization 'investigation was conducted' with active 'investigate'."),
    (re.compile(r"\b(?:make|makes|made|making)\s+(?:an?\s+)?assumption\b", re.IGNORECASE), "assume", "Replace 'make an assumption' with active verb 'assume'."),
    (re.compile(r"\b(?:make|makes|made|making)\s+(?:an?\s+)?assessment\s+(?:of)?\b", re.IGNORECASE), "assess", "Replace 'make an assessment' with active verb 'assess'."),
    (re.compile(r"\b(?:make|makes|made|making)\s+(?:an?\s+)?appearance\b", re.IGNORECASE), "appear", "Replace 'make an appearance' with 'appear'."),
    (re.compile(r"\b(?:make|makes|made|making)\s+(?:a\s+)?decision\b", re.IGNORECASE), "decide", "Replace 'make a decision' with active verb 'decide'."),
    (re.compile(r"\b(?:give|gives|gave|giving)\s+(?:an?\s+)?explanation\s+(?:of|for)?\b", re.IGNORECASE), "explain", "Replace 'give an explanation' with active verb 'explain'."),
    (re.compile(r"\b(?:reach(?:es|ed|ing)?)\s+(?:a\s+)?conclusion\b", re.IGNORECASE), "conclude", "Replace 'reach a conclusion' with active verb 'conclude'."),
    (re.compile(r"\b(?:bring|brings|brought|bringing)\s+about\s+(?:a\s+)?reduction\s+(?:in)?\b", re.IGNORECASE), "reduce", "Replace 'bring about a reduction in' with 'reduce'."),
    (re.compile(r"\b(?:the\s+)?utilization\s+of\b", re.IGNORECASE), "using", "Replace Latinate 'utilization of' with direct 'using'."),
    (re.compile(r"\b(?:the\s+)?implementation\s+of\b", re.IGNORECASE), "implementing", "Replace heavy nominalization 'implementation of' with active 'implementing'."),
    (re.compile(r"\b(?:the\s+)?establishment\s+of\b", re.IGNORECASE), "establishing", "Replace heavy nominalization 'establishment of' with 'establishing'."),
    (re.compile(r"\b(?:the\s+)?characterization\s+of\b", re.IGNORECASE), "characterizing", "Replace nominalization 'characterization of' with 'characterizing'."),
    (re.compile(r"\b(?:the\s+)?identification\s+of\b", re.IGNORECASE), "identifying", "Replace nominalization 'identification of' with 'identifying'."),
    (re.compile(r"\b(?:the\s+)?facilitation\s+of\b", re.IGNORECASE), "facilitating", "Replace heavy nominalization 'facilitation of' with 'facilitating'."),
    (re.compile(r"\b(?:the\s+)?optimization\s+of\b", re.IGNORECASE), "optimizing", "Replace heavy nominalization 'optimization of' with 'optimizing'."),
    (re.compile(r"\b(?:the\s+)?quantification\s+of\b", re.IGNORECASE), "quantifying", "Replace heavy nominalization 'quantification of' with 'quantifying'."),
    (re.compile(r"\b(?:the\s+)?differentiation\s+of\b", re.IGNORECASE), "differentiating", "Replace heavy nominalization 'differentiation of' with 'differentiating'."),
    (re.compile(r"\bis\s+applicable\s+to\b", re.IGNORECASE), "applies to", "Replace bureaucratic 'is applicable to' with active 'applies to'."),
    (re.compile(r"\bis\s+dependent\s+on\b", re.IGNORECASE), "depends on", "Replace 'is dependent on' with active 'depends on'."),
    (re.compile(r"\bis\s+indicative\s+of\b", re.IGNORECASE), "indicates", "Replace 'is indicative of' with active 'indicates'."),
]

# Suffixes that identify stand-alone nominalized zombie nouns (English, Spanish, French)
NOMINAL_SUFFIXES = (
    "tion", "tions", "ment", "ments", "ence", "ences", "ance", "ances", "ity", "ities",
    "ción", "ciones", "sión", "siones", "miento", "mientos", "ité", "ités",
)


@dataclass
class NominalizationResult:
    total_words: int
    zombie_noun_count: int
    nominalization_density_pct: float
    detected_phrases: List[Dict[str, str]]
    rating: str  # "Crisp & Active", "Moderate Nominalization", "Heavy Bureaucratic Drone"


def analyze_nominalizations(text: str) -> NominalizationResult:
    """
    Identifies nominalized zombie nouns and weak verb + noun combinations.
    Calculates density percentage and returns active verb substitution suggestions.
    """
    words = re.findall(r"\b\w+\b", text)
    total_words = len(words)
    if total_words == 0:
        return NominalizationResult(0, 0, 0.0, [], "Insufficient Text")

    detected_phrases: List[Dict[str, str]] = []

    # 1. Check multi-word weak verb + nominalization combinations
    matched_spans: List[Tuple[int, int]] = []
    for rx, repl, msg in COMMON_NOMINALIZATIONS:
        for m in rx.finditer(text):
            detected_phrases.append({
                "match": m.group(0),
                "suggestion": repl,
                "message": msg,
                "span": m.span(),
            })
            matched_spans.append(m.span())

    # 2. Count individual nominalized tokens
    zombie_count = 0
    for w in words:
        low = w.lower()
        if len(low) > 6 and any(low.endswith(sfx) for sfx in NOMINAL_SUFFIXES):
            zombie_count += 1

    density = (zombie_count / total_words) * 100.0

    if density < 4.0:
        rating = "Crisp & Active"
    elif density <= 7.5:
        rating = "Moderate Nominalization"
    else:
        rating = "Heavy Bureaucratic Drone"

    return NominalizationResult(
        total_words=total_words,
        zombie_noun_count=zombie_count,
        nominalization_density_pct=round(density, 1),
        detected_phrases=detected_phrases,
        rating=rating,
    )


# ── 2. Passive Voice & Agentless Construction Inspector ──────────────────────

# Irregular past participles commonly used in passive constructions
IRREGULAR_PARTICIPLES = {
    "been", "done", "seen", "made", "found", "shown", "given", "taken", "known",
    "observed", "performed", "conducted", "analyzed", "evaluated", "identified",
    "calculated", "measured", "assessed", "generated", "produced", "derived",
    "obtained", "determined", "achieved", "executed", "reported", "demonstrated",
    "established", "computed", "applied", "formulated", "detected", "extracted",
}

PASSIVE_REGEX = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?([a-z]+(?:ed|en|t)|"
    + "|".join(IRREGULAR_PARTICIPLES)
    + r")\b"
    # Spanish passive voice: fue/fueron/ha sido + participio
    + r"|\b(?:fue|fueron|ha\s+sido|han\s+sido|es|son)\s+(?:[a-záéíóúñ]+(?:ado|ada|ados|adas|ido|ida|idos|idas))\b"
    # French passive voice: a été/ont été/est/sont + participe
    + r"|\b(?:a\s+été|ont\s+été|fut|furent|est|sont)\s+(?:[a-zàâéèêëîïôùûüÿç]+(?:é|ée|és|ées))\b",
    re.IGNORECASE,
)


@dataclass
class PassiveVoiceResult:
    total_sentences: int
    passive_sentence_count: int
    passive_ratio_pct: float
    sample_passive_sentences: List[str]
    rating: str  # "Direct & Active", "Balanced Voice", "Excessively Passive / Hedging"


def _extract_clean_prose_sentences(text: str) -> List[str]:
    """
    Extracts genuine prose sentences, excluding bibliographies, markdown images,
    HTML comments, and URLs, while protecting abbreviations and initialisms.
    """
    # 1. Exclude bibliography / references section
    parts = re.split(r"(?mi)^[#*_\s]*(?:\d+[\.\)]\s*)?(?:References|Bibliography|Works Cited|Literature Cited)\b.*$", text, maxsplit=1)
    prose_text = parts[0] if parts[0].strip() else text

    # 2. Strip non-prose Markdown artifacts
    t = re.sub(r"<!--[\s\S]*?-->", "", prose_text)
    t = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", t)
    t = re.sub(r"https?://[^\s<>\"')]+", "", t)

    # 3. Mask abbreviations so periods do not split sentences
    t = re.sub(r"\b(et\s+al|Fig|e\.g|i\.e|vs|Dr|Prof|n\.d|Vol|pp|No|approx)\.", r"\1<DOT>", t, flags=re.IGNORECASE)
    t = re.sub(r"\b([A-Z])\.", r"\1<DOT>", t)
    t = re.sub(r"(\d+)\.(\d+)", r"\1<DOT>\2", t)

    return [
        s.strip().replace("<DOT>", ".")
        for s in re.split(r"(?<=[.!?])\s+", t)
        if len(s.strip().split()) >= 4
    ]


def analyze_passive_voice(text: str) -> PassiveVoiceResult:
    """
    Detects passive voice constructions ('to be' auxiliary + past participle).
    Returns passive sentence ratio and samples for active reframing.
    """
    raw_sentences = _extract_clean_prose_sentences(text)
    if not raw_sentences:
        return PassiveVoiceResult(0, 0, 0.0, [], "Insufficient Text")

    passive_sents: List[str] = []
    for s in raw_sentences:
        if PASSIVE_REGEX.search(s):
            passive_sents.append(s)

    total_sents = len(raw_sentences)
    passive_count = len(passive_sents)
    ratio = (passive_count / total_sents) * 100.0 if total_sents else 0.0

    if ratio < 20.0:
        rating = "Direct & Active"
    elif ratio <= 35.0:
        rating = "Balanced Voice"
    else:
        rating = "Excessively Passive / Hedging"

    return PassiveVoiceResult(
        total_sentences=total_sents,
        passive_sentence_count=passive_count,
        passive_ratio_pct=round(ratio, 1),
        sample_passive_sentences=passive_sents[:5],
        rating=rating,
    )


# ── 3. Sentence Opener Variety ("Opener Rut") Inspector ─────────────────────

@dataclass
class SentenceOpenerResult:
    total_sentences: int
    top_openers: List[Tuple[str, int, float]]  # (word, count, percentage)
    opener_ruts: List[Tuple[int, int, str]]   # consecutive sentences starting with same word: (start_idx, end_idx, word)
    diversity_score: float                     # 0 - 100
    rating: str                                # "Dynamic Openers", "Moderate Variety", "Opener Rut (Monotonous)"


def analyze_sentence_openers(text: str) -> SentenceOpenerResult:
    """
    Analyzes sentence-starter diversity to detect formulaic openers
    (e.g., 5 consecutive sentences beginning with 'The', 'This', or 'By').
    Excludes non-prose elements like references, URLs, and image tags.
    """
    raw_sentences = _extract_clean_prose_sentences(text)
    if not raw_sentences:
        return SentenceOpenerResult(0, [], [], 100.0, "Insufficient Text")

    openers: List[str] = []
    for s in raw_sentences:
        # Extract first alphanumeric word
        m = re.match(r"^[^\w]*([a-zA-Z]+)", s)
        if m:
            openers.append(m.group(1).title())
        else:
            openers.append("Other")

    total = len(openers)
    # Count frequency of each opener
    counts: Dict[str, int] = {}
    for op in openers:
        counts[op] = counts.get(op, 0) + 1

    sorted_openers = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    top_openers = [
        (word, count, round((count / total) * 100.0, 1))
        for word, count in sorted_openers[:5]
    ]

    # Detect consecutive ruts: 3 or more consecutive sentences starting with the same word
    ruts: List[Tuple[int, int, str]] = []
    if total >= 3:
        cur_start = 0
        cur_word = openers[0]
        cur_len = 1
        for i in range(1, total):
            if openers[i].lower() == cur_word.lower():
                cur_len += 1
            else:
                if cur_len >= 3:
                    ruts.append((cur_start + 1, i, cur_word))
                cur_start = i
                cur_word = openers[i]
                cur_len = 1
        if cur_len >= 3:
            ruts.append((cur_start + 1, total, cur_word))

    # Diversity score: unique openers ratio penalized by top opener dominance
    unique_count = len(counts)
    unique_ratio = unique_count / total if total else 1.0
    top_dominance = (sorted_openers[0][1] / total) if sorted_openers else 0.0

    raw_score = (unique_ratio * 70.0) + (max(0.0, 1.0 - top_dominance) * 30.0)
    if ruts:
        raw_score -= len(ruts) * 15.0
    diversity_score = max(0.0, min(100.0, round(raw_score, 1)))

    if diversity_score >= 70.0 and not ruts:
        rating = "Dynamic Openers"
    elif diversity_score >= 50.0:
        rating = "Moderate Variety"
    else:
        rating = "Opener Rut (Monotonous)"

    return SentenceOpenerResult(
        total_sentences=total,
        top_openers=top_openers,
        opener_ruts=ruts,
        diversity_score=diversity_score,
        rating=rating,
    )
