"""
docx_exporter.py — Markdown to Microsoft Word (.docx) Converter
==============================================================
Exports remediated or paraphrased Markdown prose back into clean,
well-formatted Microsoft Word (.docx) documents, preserving headings,
bullet lists, numbered lists, and bold/italic formatting.
"""

from __future__ import annotations

import io
import re
from typing import Optional


def markdown_to_docx_bytes(markdown_text: str, title: Optional[str] = None) -> bytes:
    """
    Converts a Markdown string to a formatted Microsoft Word (.docx) file in bytes.
    Preserves:
      - Headings (#, ##, ###)
      - Bullet points (*, -)
      - Numbered lists (1., 2.)
      - Bold (**text**) and Italic (*text*) formatting
      - Clean paragraph spacing
    """
    import docx
    from docx.shared import Inches, Pt, RGBColor

    doc = docx.Document()

    # Configure base styles
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    if title:
        doc.add_heading(title, level=0)

    lines = markdown_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()

        # Skip empty lines (Word handles paragraph spacing)
        if not line:
            i += 1
            continue

        # Skip HTML comments like <!-- Image: crest -->
        if line.startswith("<!--") and line.endswith("-->"):
            i += 1
            continue

        # Headings
        if line.startswith("### "):
            doc.add_heading(line[4:].strip(), level=3)
            i += 1
            continue
        elif line.startswith("## "):
            doc.add_heading(line[3:].strip(), level=2)
            i += 1
            continue
        elif line.startswith("# "):
            doc.add_heading(line[2:].strip(), level=1)
            i += 1
            continue

        # Bullet list
        if line.startswith(("- ", "* ", "+ ")):
            p = doc.add_paragraph(style="List Bullet")
            _add_formatted_runs(p, line[2:].strip())
            i += 1
            continue

        # Numbered list: e.g. "1. " or "2. "
        num_match = re.match(r"^\d+\.\s+", line)
        if num_match:
            p = doc.add_paragraph(style="List Number")
            _add_formatted_runs(p, line[num_match.end():].strip())
            i += 1
            continue

        # Blockquote: e.g. "> quote"
        if line.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.4)
            run = p.add_run(line[2:].strip())
            run.italic = True
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            i += 1
            continue

        # Standard Paragraph
        p = doc.add_paragraph()
        _add_formatted_runs(p, line)
        i += 1

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _add_formatted_runs(paragraph, text: str):
    """
    Parses inline bold (**bold**) and italic (*italic*) tokens and
    appends styled runs to a docx paragraph.
    """
    # Regex splits by bold and italic markers
    tokens = re.split(r"(\*\*.*?\*\*|\*[^\*]+?\*|`.*?`)", text)
    for token in tokens:
        if not token:
            continue
        if token.startswith("**") and token.endswith("**") and len(token) > 4:
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("*") and token.endswith("*") and len(token) > 2:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        elif token.startswith("`") and token.endswith("`") and len(token) > 2:
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
        else:
            paragraph.add_run(token)
