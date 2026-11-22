"""
voiceprint.py — Author Stylistic Baseline & Voice Drift Profiler
================================================================
Constructs an empirical "voiceprint" from an author's verified human writing
samples (sentence cadence variance, Shannon entropy, vocabulary profile,
transition distribution) and calculates Voice Drift when evaluating new drafts
to detect synthetic takeover or deviation from the author's authentic style.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class VoiceprintProfile:
    author_name: str
    sample_count: int
    total_words: int
    mean_sentence_length: float
    sentence_length_std_dev: float
    lexical_entropy: float
    type_token_ratio: float
    em_dash_frequency_per_1k: float
    semicolon_frequency_per_1k: float
    passive_voice_ratio: float
    favorite_transitions: List[Tuple[str, int]]
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> VoiceprintProfile:
        return cls(**data)


@dataclass
class SentenceDriftAnomaly:
    sentence_index: int
    sentence_text: str
    word_count: int
    expected_mean: float
    z_score: float
    reason: str


@dataclass
class VoiceDriftReport:
    author_name: str
    overall_drift_score: float  # 0.0 (identical) to 100.0 (complete stylistic divergence)
    drift_status: str           # "AUTHENTIC VOICE", "MODERATE VOICE DRIFT", "HIGH VOICE DRIFT (PROBABLE AI REWRITE)"
    target_words: int
    target_sentences: int
    target_mean_length: float
    target_burstiness: float
    target_entropy: float
    baseline_mean_length: float
    baseline_burstiness: float
    baseline_entropy: float
    metric_deltas: Dict[str, float]
    anomalous_sentences: List[SentenceDriftAnomaly]
    summary_advice: str


def _calculate_entropy(tokens: List[str]) -> float:
    if not tokens:
        return 0.0
    freq: Dict[str, int] = {}
    for t in tokens:
        freq[t] = freq.get(t, 0) + 1
    total = len(tokens)
    vocab_size = len(freq)
    if vocab_size <= 1:
        return 0.0
    entropy = -sum((cnt / total) * math.log2(cnt / total) for cnt in freq.values())
    return entropy / math.log2(vocab_size)


def _split_sentences(text: str) -> List[str]:
    clean = re.sub(r"<!--[\s\S]*?-->", "", text)
    clean = re.sub(r"https?://\S+", "", clean)
    clean = re.sub(r"\b(et\s+al|Fig|e\.g|i\.e|vs|Dr|Prof)\.", r"\1<DOT>", clean, flags=re.I)
    raw = [s.strip().replace("<DOT>", ".") for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    return [s for s in raw if len(re.findall(r"\b\w+\b", s)) >= 3]


def build_voiceprint(
    samples: List[str],
    author_name: str = "Author",
) -> VoiceprintProfile:
    """
    Ingests multiple human-authored texts and builds a composite voiceprint profile.
    """
    import datetime

    combined_text = "\n\n".join(samples)
    sentences = _split_sentences(combined_text)
    words = re.findall(r"\b[a-zA-Z]+\b", combined_text.lower())

    if not words or not sentences:
        return VoiceprintProfile(
            author_name=author_name,
            sample_count=len(samples),
            total_words=0,
            mean_sentence_length=18.0,
            sentence_length_std_dev=6.5,
            lexical_entropy=0.72,
            type_token_ratio=0.45,
            em_dash_frequency_per_1k=1.0,
            semicolon_frequency_per_1k=0.5,
            passive_voice_ratio=15.0,
            favorite_transitions=[],
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )

    lengths = [len(re.findall(r"\b\w+\b", s)) for s in sentences]
    mean_len = sum(lengths) / len(lengths)
    var = sum((l - mean_len) ** 2 for l in lengths) / len(lengths)
    std_dev = math.sqrt(var)

    entropy = _calculate_entropy(words)
    ttr = len(set(words)) / len(words)

    total_w = len(words)
    em_dashes = len(re.findall(r"—|--", combined_text))
    em_rate = (em_dashes / max(1, total_w)) * 1000.0

    semicolons = combined_text.count(";")
    semi_rate = (semicolons / max(1, total_w)) * 1000.0

    # Passive voice count
    passive_matches = re.findall(r"\b(?:is|are|was|were|been|being)\s+([a-z]+ed|[a-z]+en)\b", combined_text, re.I)
    passive_pct = (len(passive_matches) / max(1, len(sentences))) * 100.0

    # Common transitions
    transitions = ["however", "furthermore", "moreover", "therefore", "consequently", "specifically", "in contrast", "notably"]
    found_trans: Dict[str, int] = {}
    for tr in transitions:
        cnt = len(re.findall(r"\b" + re.escape(tr) + r"\b", combined_text, re.I))
        if cnt > 0:
            found_trans[tr] = cnt
    sorted_trans = sorted(found_trans.items(), key=lambda x: x[1], reverse=True)

    return VoiceprintProfile(
        author_name=author_name,
        sample_count=len(samples),
        total_words=total_w,
        mean_sentence_length=round(mean_len, 2),
        sentence_length_std_dev=round(std_dev, 2),
        lexical_entropy=round(entropy, 4),
        type_token_ratio=round(ttr, 4),
        em_dash_frequency_per_1k=round(em_rate, 2),
        semicolon_frequency_per_1k=round(semi_rate, 2),
        passive_voice_ratio=round(passive_pct, 2),
        favorite_transitions=sorted_trans[:6],
        created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )


def analyze_voice_drift(
    target_text: str,
    profile: VoiceprintProfile,
) -> VoiceDriftReport:
    """
    Compares a candidate document against the author's voiceprint profile,
    evaluating stylistic deviation (burstiness shift, entropy collapse, pacing drift).
    """
    target_sentences = _split_sentences(target_text)
    target_words = re.findall(r"\b[a-zA-Z]+\b", target_text.lower())

    if not target_sentences or len(target_words) < 20:
        return VoiceDriftReport(
            author_name=profile.author_name,
            overall_drift_score=0.0,
            drift_status="INSUFFICIENT TEXT (< 20 words)",
            target_words=len(target_words),
            target_sentences=len(target_sentences),
            target_mean_length=0.0,
            target_burstiness=0.0,
            target_entropy=0.0,
            baseline_mean_length=profile.mean_sentence_length,
            baseline_burstiness=profile.sentence_length_std_dev,
            baseline_entropy=profile.lexical_entropy,
            metric_deltas={},
            anomalous_sentences=[],
            summary_advice="Document is too short for voice drift calculation.",
        )

    t_lengths = [len(re.findall(r"\b\w+\b", s)) for s in target_sentences]
    t_mean = sum(t_lengths) / len(t_lengths)
    t_var = sum((l - t_mean) ** 2 for l in t_lengths) / len(t_lengths)
    t_burst = math.sqrt(t_var)
    t_entr = _calculate_entropy(target_words)

    # Compute individual metric divergence
    mean_delta = abs(t_mean - profile.mean_sentence_length)
    burst_delta = abs(t_burst - profile.sentence_length_std_dev)
    entr_delta = abs(t_entr - profile.lexical_entropy)

    # Weighted drift score calculation (0 to 100)
    # 1. Burstiness collapse or divergence: max 40 pts
    burst_penalty = min(40.0, (burst_delta / max(1.0, profile.sentence_length_std_dev)) * 40.0)
    # 2. Entropy collapse: max 30 pts
    entr_penalty = min(30.0, (entr_delta / max(0.1, profile.lexical_entropy)) * 30.0)
    # 3. Mean length drift: max 30 pts
    mean_penalty = min(30.0, (mean_delta / max(2.0, profile.mean_sentence_length)) * 30.0)

    drift_score = min(100.0, round(burst_penalty + entr_penalty + mean_penalty, 1))

    if drift_score < 25.0:
        status = "AUTHENTIC VOICE (Matches Author Fingerprint)"
    elif drift_score < 50.0:
        status = "MODERATE VOICE DRIFT (Noticeable stylistic shift)"
    else:
        status = "HIGH VOICE DRIFT (Probable AI Ghostwriting / Uncalibrated Rewrite)"

    # Identify sentence-level outliers (> 2.5 standard deviations from author mean)
    anomalies: List[SentenceDriftAnomaly] = []
    base_std = max(2.0, profile.sentence_length_std_dev)
    for idx, s in enumerate(target_sentences):
        w_cnt = len(re.findall(r"\b\w+\b", s))
        z = (w_cnt - profile.mean_sentence_length) / base_std
        if abs(z) >= 2.5:
            reason = "Atypically long sentence" if z > 0 else "Atypically short fragment"
            anomalies.append(
                SentenceDriftAnomaly(
                    sentence_index=idx + 1,
                    sentence_text=s[:100] + ("…" if len(s) > 100 else ""),
                    word_count=w_cnt,
                    expected_mean=profile.mean_sentence_length,
                    z_score=round(z, 2),
                    reason=reason,
                )
            )

    advice_items = []
    if t_burst < profile.sentence_length_std_dev - 2.0:
        advice_items.append(f"Sentence rhythm is flatter ({t_burst:.1f}) than your natural baseline ({profile.sentence_length_std_dev:.1f}). Mix short and long sentences.")
    if t_entr < profile.lexical_entropy - 0.08:
        advice_items.append(f"Vocabulary diversity ({t_entr:.3f}) is compressed compared to your usual range ({profile.lexical_entropy:.3f}).")
    if not advice_items:
        advice_items.append("Text conforms closely to the author's verified sentence rhythm and lexical density.")

    return VoiceDriftReport(
        author_name=profile.author_name,
        overall_drift_score=drift_score,
        drift_status=status,
        target_words=len(target_words),
        target_sentences=len(target_sentences),
        target_mean_length=round(t_mean, 1),
        target_burstiness=round(t_burst, 1),
        target_entropy=round(t_entr, 3),
        baseline_mean_length=profile.mean_sentence_length,
        baseline_burstiness=profile.sentence_length_std_dev,
        baseline_entropy=profile.lexical_entropy,
        metric_deltas={
            "mean_length_delta": round(t_mean - profile.mean_sentence_length, 1),
            "burstiness_delta": round(t_burst - profile.sentence_length_std_dev, 1),
            "entropy_delta": round(t_entr - profile.lexical_entropy, 3),
        },
        anomalous_sentences=anomalies[:5],
        summary_advice=" ".join(advice_items),
    )
