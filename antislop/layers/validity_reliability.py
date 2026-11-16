"""
validity_reliability.py — Word Budgeting, Construct Validity & Stylistic Reliability
=====================================================================================
Analyzes:
  1. Word Budget Control: Pacing against target limits (min/max word counts).
  2. Construct Validity: Information density (content words vs syntactic padding/filler).
  3. Measurement Reliability: Intra-document stylistic consistency (split-half
     variance to detect "patchwork" or split-brain human/AI co-authorship).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# High-frequency grammatical function / filler words
FUNCTION_WORDS = {
    "a", "about", "above", "across", "after", "again", "against", "all", "almost",
    "also", "although", "always", "am", "among", "an", "and", "another", "any",
    "are", "as", "at", "be", "because", "been", "before", "being", "between",
    "both", "but", "by", "can", "could", "did", "do", "does", "doing", "down",
    "during", "each", "either", "for", "from", "further", "furthermore", "had",
    "has", "have", "having", "he", "her", "here", "hers", "herself", "him",
    "himself", "his", "how", "i", "if", "in", "into", "is", "it", "its", "itself",
    "just", "may", "me", "might", "more", "moreover", "most", "much", "must", "my",
    "myself", "neither", "no", "nor", "not", "now", "of", "off", "on", "once",
    "only", "or", "other", "our", "ours", "ourselves", "out", "over", "own",
    "same", "she", "should", "so", "some", "such", "than", "that", "the", "their",
    "theirs", "them", "themselves", "then", "there", "these", "they", "this",
    "those", "through", "to", "too", "under", "until", "up", "very", "was", "we",
    "were", "what", "when", "where", "which", "while", "who", "whom", "why",
    "will", "with", "would", "yet", "you", "your", "yours", "yourself",
}


@dataclass
class SectionCadence:
    section_index: int
    word_count: int
    sentence_count: int
    mean_sentence_length: float
    content_density_pct: float


@dataclass
class ValidityReliabilityReport:
    total_words: int
    target_words: Optional[int]
    budget_delta_words: int
    budget_delta_pct: float
    budget_status: str             # "Within Target (±10%)", "Over Budget", "Under Budget", "No Target Set"
    suggested_budget_action: str   # "Maintain length", "Trim ~X words", "Expand ~X words"
    
    # Construct Validity (Information Density)
    content_word_count: int
    filler_word_count: int
    content_density_pct: float     # Content words / total words * 100
    validity_rating: str           # "High Density (Substantive)", "Moderate Density", "Padded Filler (Low Validity)"
    
    # Stylistic Reliability (Intra-Document Consistency)
    reliability_score: float       # 0 to 100
    reliability_rating: str        # "Cohesive Voice (High Reliability)", "Moderate Consistency", "Patchwork Style (Erratic Co-Authorship)"
    section_breakdown: List[SectionCadence] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_words": self.total_words,
            "target_words": self.target_words,
            "budget_delta_words": self.budget_delta_words,
            "budget_delta_pct": round(self.budget_delta_pct, 1),
            "budget_status": self.budget_status,
            "suggested_budget_action": self.suggested_budget_action,
            "content_word_count": self.content_word_count,
            "filler_word_count": self.filler_word_count,
            "content_density_pct": round(self.content_density_pct, 1),
            "validity_rating": self.validity_rating,
            "reliability_score": round(self.reliability_score, 1),
            "reliability_rating": self.reliability_rating,
            "section_count": len(self.section_breakdown),
        }


def evaluate_validity_and_reliability(
    text: str,
    target_words: Optional[int] = None,
    tolerance_pct: float = 10.0,
) -> ValidityReliabilityReport:
    """
    Evaluates word budget control, construct validity (lexical density),
    and measurement reliability (intra-document cadence consistency).
    """
    words = re.findall(r"\b\w+\b", text.lower())
    total_words = len(words)

    # ── 1. Word Budget Tracking ───────────────────────────────────────────────
    if target_words and target_words > 0:
        delta_words = total_words - target_words
        delta_pct = (delta_words / target_words) * 100.0
        
        if abs(delta_pct) <= tolerance_pct:
            budget_status = f"✓ Within Target Budget ({total_words:,} / {target_words:,} words, {delta_pct:+.1f}%)"
            suggested_action = "Length is calibrated. Maintain current length."
        elif delta_words > 0:
            budget_status = f"⚠️ Over Budget by {abs(delta_words):,} words ({delta_pct:+.1f}%)"
            suggested_action = f"Trim approximately {abs(delta_words):,} words to meet assignment limits."
        else:
            budget_status = f"ℹ️ Under Budget by {abs(delta_words):,} words ({delta_pct:+.1f}%)"
            suggested_action = f"Expand key arguments with approximately {abs(delta_words):,} substantive words."
    else:
        delta_words = 0
        delta_pct = 0.0
        budget_status = f"{total_words:,} words (No target set)"
        suggested_action = "Set a target word count in the sidebar to track assignment budgets."

    # ── 2. Construct Validity (Information Density) ───────────────────────────
    content_words = [w for w in words if w not in FUNCTION_WORDS and len(w) > 1]
    content_count = len(content_words)
    filler_count = total_words - content_count
    
    content_density_pct = (content_count / total_words * 100.0) if total_words > 0 else 0.0

    if content_density_pct >= 52.0:
        validity_rating = "High Informational Density (Substantive)"
    elif content_density_pct >= 42.0:
        validity_rating = "Moderate Informational Density"
    else:
        validity_rating = "Diluted / Padded Prose (Low Validity)"

    # ── 3. Measurement Reliability (Intra-Document Consistency) ───────────────
    # Split document into paragraphs or sections of ~150-250 words
    paragraphs = [p.strip() for p in text.split("\n\n") if len(re.findall(r"\b\w+\b", p)) >= 15]
    
    sections: List[SectionCadence] = []
    if len(paragraphs) >= 3:
        for idx, p in enumerate(paragraphs):
            p_words = re.findall(r"\b\w+\b", p.lower())
            p_sentences = [s for s in re.split(r"[.!?]+", p) if len(s.strip()) > 3]
            p_content = [w for w in p_words if w not in FUNCTION_WORDS]
            
            mean_sent = (len(p_words) / len(p_sentences)) if p_sentences else 0.0
            p_density = (len(p_content) / len(p_words) * 100.0) if p_words else 0.0
            
            sections.append(
                SectionCadence(
                    section_index=idx + 1,
                    word_count=len(p_words),
                    sentence_count=len(p_sentences),
                    mean_sentence_length=round(mean_sent, 1),
                    content_density_pct=round(p_density, 1),
                )
            )

        # Calculate Coefficient of Variation (CV = std_dev / mean) across sections
        density_values = [s.content_density_pct for s in sections]
        mean_density = sum(density_values) / len(density_values) if density_values else 1.0
        var_density = sum((d - mean_density) ** 2 for d in density_values) / len(density_values) if density_values else 0.0
        std_density = math.sqrt(var_density)
        cv = (std_density / mean_density) if mean_density > 0 else 0.0

        # Reliability score (100 = perfectly cohesive voice, lower = erratic patchwork)
        raw_reliability = 100.0 - (cv * 150.0)
        reliability_score = max(20.0, min(100.0, raw_reliability))
    else:
        # Document too short to exhibit split-half variance
        reliability_score = 90.0
        sections = []

    if reliability_score >= 82.0:
        reliability_rating = "Cohesive Voice (High Stylistic Reliability)"
    elif reliability_score >= 65.0:
        reliability_rating = "Moderate Stylistic Consistency"
    else:
        reliability_rating = "Patchwork Style (Erratic / Mixed Authorship Warning)"

    return ValidityReliabilityReport(
        total_words=total_words,
        target_words=target_words,
        budget_delta_words=delta_words,
        budget_delta_pct=delta_pct,
        budget_status=budget_status,
        suggested_budget_action=suggested_action,
        content_word_count=content_count,
        filler_word_count=filler_count,
        content_density_pct=content_density_pct,
        validity_rating=validity_rating,
        reliability_score=reliability_score,
        reliability_rating=reliability_rating,
        section_breakdown=sections,
    )
