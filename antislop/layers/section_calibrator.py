"""
section_calibrator.py — Section-Aware IMRaD Manuscript Calibrator
=================================================================
Deconstructs academic and technical papers into distinct IMRaD sections
(Abstract, Introduction, Methods, Results, Discussion, Conclusion) and
applies section-calibrated tolerances to eliminate false-positive slop flags
in dry technical sections while strictly policing narrative sections.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import SlopReport


SECTION_PATTERNS = [
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?Abstract\b", "abstract"),
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?Introduction\b", "introduction"),
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?(?:Related\s+Work|Literature\s+Review|Background)\b", "background"),
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?(?:Methods|Methodology|Materials\s+and\s+Methods|Experimental\s+Setup)\b", "methods"),
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?(?:Results|Experiments|Findings|Evaluation)\b", "results"),
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?(?:Discussion|Analysis)\b", "discussion"),
    (r"(?mi)^#{1,3}\s*(?:\d+[\.\)]\s*)?(?:Conclusion|Concluding\s+Remarks|Future\s+Work)\b", "conclusion"),
]

# Section-specific tolerance benchmarks:
# Methods: low entropy and low burstiness are expected (chemical protocols, equations, parameter tables).
# Introductions: high burstiness and varied vocabulary are required.
SECTION_PROFILES = {
    "abstract": {"min_burst": 5.0, "min_entropy": 0.65, "allowed_em_dash": 1.5, "weight": 0.15},
    "introduction": {"min_burst": 6.5, "min_entropy": 0.68, "allowed_em_dash": 2.0, "weight": 0.20},
    "background": {"min_burst": 5.5, "min_entropy": 0.62, "allowed_em_dash": 1.5, "weight": 0.15},
    "methods": {"min_burst": 3.5, "min_entropy": 0.50, "allowed_em_dash": 1.0, "weight": 0.15},
    "results": {"min_burst": 4.5, "min_entropy": 0.58, "allowed_em_dash": 1.5, "weight": 0.15},
    "discussion": {"min_burst": 6.0, "min_entropy": 0.66, "allowed_em_dash": 2.0, "weight": 0.15},
    "conclusion": {"min_burst": 5.5, "min_entropy": 0.65, "allowed_em_dash": 1.5, "weight": 0.05},
    "general": {"min_burst": 5.5, "min_entropy": 0.64, "allowed_em_dash": 1.5, "weight": 1.0},
}


@dataclass
class IMRaDSection:
    title: str
    section_type: str  # 'abstract' | 'introduction' | 'methods' | etc.
    text: str
    word_count: int
    raw_score: float
    calibrated_score: float
    status: str
    diagnostics_count: int
    pacing_note: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class IMRaDManuscriptReport:
    total_words: int
    section_count: int
    detected_imrad_types: List[str]
    sections: List[IMRaDSection]
    overall_calibrated_score: float
    overall_status: str
    summary_verdict: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_words": self.total_words,
            "section_count": self.section_count,
            "detected_imrad_types": self.detected_imrad_types,
            "overall_calibrated_score": round(self.overall_calibrated_score, 1),
            "overall_status": self.overall_status,
            "summary_verdict": self.summary_verdict,
            "sections": [s.to_dict() for s in self.sections],
        }


def segment_imrad_sections(text: str) -> List[Tuple[str, str, str]]:
    """
    Splits document into (title, section_type, content) tuples based on headings.
    """
    # Find all section heading positions
    matches: List[Tuple[int, str, str]] = []
    for pat, stype in SECTION_PATTERNS:
        for m in re.finditer(pat, text):
            title = m.group(0).lstrip("#").strip()
            matches.append((m.start(), title, stype))

    # Also detect general markdown headings (## Heading) if no formal IMRaD headings match
    if not matches:
        for m in re.finditer(r"(?mi)^#{1,3}\s+([^\n]+)$", text):
            title = m.group(1).strip()
            # Infer section type from title keywords
            t_low = title.lower()
            stype = "general"
            for _, st in SECTION_PATTERNS:
                if st in t_low:
                    stype = st
                    break
            matches.append((m.start(), title, stype))

    matches.sort(key=lambda x: x[0])

    if not matches:
        return [("Full Manuscript", "general", text)]

    sections: List[Tuple[str, str, str]] = []
    # If text starts before the first heading (e.g. abstract or title), preserve it
    if matches[0][0] > 100:
        preamble = text[:matches[0][0]].strip()
        if len(re.findall(r"\b\w+\b", preamble)) > 20:
            sections.append(("Preamble / Abstract", "abstract", preamble))

    for idx, (start_pos, title, stype) in enumerate(matches):
        end_pos = matches[idx + 1][0] if idx + 1 < len(matches) else len(text)
        content = text[start_pos:end_pos].strip()
        sections.append((title, stype, content))

    return sections


def calibrate_imrad_manuscript(
    text: str,
    pipeline: Optional[AntislopPipeline] = None,
) -> IMRaDManuscriptReport:
    """
    Parses a manuscript into IMRaD sections and scores each section using calibrated tolerances.
    """
    pipe = pipeline or AntislopPipeline()
    segments = segment_imrad_sections(text)
    evaluated_sections: List[IMRaDSection] = []

    total_words = 0
    weighted_score_sum = 0.0
    total_weights = 0.0

    for title, stype, sec_text in segments:
        words = len(re.findall(r"\b\w+\b", sec_text))
        if words < 10:
            continue
        total_words += words

        # Analyze with active pipeline
        report = pipe.analyze(sec_text, auto_sanitize=True)
        raw_score = report.score
        metrics = report.metrics
        bench = SECTION_PROFILES.get(stype, SECTION_PROFILES["general"])

        # Section-calibrated adjustment:
        # In Methods/Results, don't penalize low burstiness or technical domain repetitions
        calibrated_score = raw_score
        pacing_note = "Pacing balanced."

        if stype == "methods":
            # If penalised for low burstiness or entropy, restore up to 15 points
            if metrics.burstiness < 6.0 and metrics.burstiness >= bench["min_burst"]:
                calibrated_score = min(100.0, calibrated_score + 10.0)
                pacing_note = f"Methods calibrated: Low burstiness ({metrics.burstiness:.1f}) permitted for technical protocol."
        elif stype == "results":
            if metrics.lexical_entropy < 0.65 and metrics.lexical_entropy >= bench["min_entropy"]:
                calibrated_score = min(100.0, calibrated_score + 8.0)
                pacing_note = f"Results calibrated: Numerical listing density permitted ({metrics.lexical_entropy:.2f} entropy)."
        elif stype == "introduction":
            if metrics.burstiness < bench["min_burst"]:
                calibrated_score = max(0.0, calibrated_score - 5.0)
                pacing_note = f"Introduction notice: Requires higher rhythmic cadence (got {metrics.burstiness:.1f}, target {bench['min_burst']:.1f}+)."
        elif stype == "discussion":
            # Discussion must be punchy and devoid of filler
            pacing_note = "Discussion monitored for synthetic concluding puffery."

        status = "PASSED" if calibrated_score >= 85.0 else ("FLAGGED" if calibrated_score >= 60.0 else "REJECTED")

        evaluated_sections.append(
            IMRaDSection(
                title=title,
                section_type=stype,
                text=sec_text,
                word_count=words,
                raw_score=round(raw_score, 1),
                calibrated_score=round(calibrated_score, 1),
                status=status,
                diagnostics_count=len(report.diagnostics),
                pacing_note=pacing_note,
            )
        )

        w = bench.get("weight", 1.0)
        weighted_score_sum += calibrated_score * w
        total_weights += w

    overall_score = round(weighted_score_sum / max(0.01, total_weights), 1) if evaluated_sections else 100.0
    overall_status = "PASSED" if overall_score >= 85.0 else ("FLAGGED" if overall_score >= 60.0 else "REJECTED")

    stypes_found = list(dict.fromkeys(s.section_type for s in evaluated_sections))
    verdict = (
        f"Manuscript evaluated across {len(evaluated_sections)} sections with IMRaD domain tolerances. "
        f"Overall Calibrated Score: {overall_score:.1f}/100 ({overall_status})."
    )

    return IMRaDManuscriptReport(
        total_words=total_words,
        section_count=len(evaluated_sections),
        detected_imrad_types=stypes_found,
        sections=evaluated_sections,
        overall_calibrated_score=overall_score,
        overall_status=overall_status,
        summary_verdict=verdict,
    )
