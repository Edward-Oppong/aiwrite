"""
paragraph_heatmap.py — Paragraph-by-Paragraph Document Density & Minimap
========================================================================
Deconstructs large manuscripts into individual paragraphs and evaluates
local quality scores, diagnostic clusters, and sentence cadence.
Enables visual document minimaps and section heatmaps.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, TYPE_CHECKING

if TYPE_CHECKING:
    from antislop.core.pipeline import AntislopPipeline


@dataclass
class ParagraphHeatmapItem:
    paragraph_index: int
    text_preview: str
    full_text: str
    word_count: int
    score: float
    status: str  # "CLEAN", "WARNING", "FLIP_SLOP"
    diagnostics_count: int
    color_hex: str
    issues: List[str] = field(default_factory=list)


def generate_paragraph_heatmap(text: str, pipeline: AntislopPipeline, max_paragraphs: int = 40) -> List[ParagraphHeatmapItem]:
    """
    Splits text into substantive paragraphs and scores each independently.
    Caps at `max_paragraphs` to preserve high UI responsiveness on massive manuscripts.
    """
    raw_paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    items: List[ParagraphHeatmapItem] = []

    for i, p in enumerate(raw_paras):
        if len(items) >= max_paragraphs:
            break
        words = len(re.findall(r"\b\w+\b", p))
        if words < 15:
            # Skip titles, headings, and single-line artifacts
            continue

        rep = pipeline.analyze(p, auto_sanitize=False)
        p_score = rep.score
        diag_count = len(rep.diagnostics)

        if p_score >= 85:
            p_status = "CLEAN"
            p_color = "#22c55e"  # Green
        elif p_score >= 60:
            p_status = "WARNING"
            p_color = "#f59e0b"  # Amber
        else:
            p_status = "FLAGGED"
            p_color = "#ef4444"  # Red

        preview = p[:90].replace("\n", " ").strip() + ("…" if len(p) > 90 else "")
        issue_msgs = [d.message for d in rep.diagnostics[:3]]

        items.append(ParagraphHeatmapItem(
            paragraph_index=len(items) + 1,
            text_preview=preview,
            full_text=p,
            word_count=words,
            score=round(p_score, 1),
            status=p_status,
            diagnostics_count=diag_count,
            color_hex=p_color,
            issues=issue_msgs,
        ))

    return items
