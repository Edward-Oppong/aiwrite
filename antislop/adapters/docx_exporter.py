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
    r"""
    Converts a Markdown string to a formatted Microsoft Word (.docx) file in bytes.
    Preserves:
      - Headings (#, ##, ###) as native Word Heading styles
      - Bullet points (*, -) as native Word bullet lists
      - Numbered lists (1., 2.) as native Word number lists
      - Bold (**text**) and Italic (*text*) formatting
      - Clean paragraph spacing
    Strips raw markdown syntax:
      - Embedded images (![alt](url)) and comments (<!-- ... -->)
      - Raw markdown links ([text](url) -> formatted text)
      - Backslash escapes (e.g. doi\.org -> doi.org)
    """
    try:
        import docx
        from docx.shared import Inches, Pt, RGBColor
    except ImportError:
        raise RuntimeError("python-docx is not installed. Please install it with: pip install python-docx")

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

        # Skip standalone Markdown image tags: ![Image: ...](...)
        if re.match(r"^!\[[^\]]*\]\([^)]+\)$", line.strip()):
            i += 1
            continue

        # Clean backslash escapes (e.g., \., \-, \_)
        line = re.sub(r"\\([.\-_*\[\]()<>#+!~`])", r"\1", line)

        # Headings
        if line.startswith("### "):
            h_text = _clean_inline_markdown(line[4:].strip())
            doc.add_heading(h_text, level=3)
            i += 1
            continue
        elif line.startswith("## "):
            h_text = _clean_inline_markdown(line[3:].strip())
            doc.add_heading(h_text, level=2)
            i += 1
            continue
        elif line.startswith("# "):
            h_text = _clean_inline_markdown(line[2:].strip())
            doc.add_heading(h_text, level=1)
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
            clean_quote = re.sub(r"^>\s*(?:\[![A-Z]+\]\s*)?", "", line)
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.4)
            run = p.add_run(clean_quote.strip())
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


def _clean_inline_markdown(text: str) -> str:
    """Removes bold/italic/link syntax for clean heading text."""
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
    t = re.sub(r"\*([^*]+)\*", r"\1", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return t.strip()


def strip_markdown_to_plain_text(markdown_text: str) -> str:
    """
    Strips all Markdown markup, syntax symbols, escapes, and tags,
    producing pure, unformatted, publication-ready plain prose text.
    """
    t = markdown_text
    # 1. Remove HTML comments <!-- ... -->
    t = re.sub(r"<!--[\s\S]*?-->", "", t)
    # 2. Remove markdown images ![alt](url)
    t = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", t)
    # 3. Convert markdown links [text](url) -> text
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    # 4. Remove GitHub alert tags like > [!WARNING]
    t = re.sub(r"^>\s*\[![A-Z]+\]\s*", "", t, flags=re.MULTILINE)
    # 5. Remove blockquote markers
    t = re.sub(r"^>\s*", "", t, flags=re.MULTILINE)
    # 6. Remove headings #, ##, ###
    t = re.sub(r"^#{1,6}\s+", "", t, flags=re.MULTILINE)
    # 7. Remove bold/italic markers
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
    t = re.sub(r"\*([^*]+)\*", r"\1", t)
    t = re.sub(r"__([^_]+)__", r"\1", t)
    t = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", t)
    # 8. Remove inline code backticks `code` -> code
    t = re.sub(r"`([^`]+)`", r"\1", t)
    # 9. Remove fenced code delimiters
    t = re.sub(r"```[a-zA-Z0-9_-]*\n?", "", t)
    # 10. Unescape markdown backslashes (e.g. \., \-, \_)
    t = re.sub(r"\\([.\-_*\[\]()<>#+!~`])", r"\1", t)
    # 11. Normalize excess blank lines
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _add_formatted_runs(paragraph, text: str):
    """
    Parses inline bold (**bold**), italic (*italic*), and links [text](url)
    and appends styled runs to a docx paragraph without raw markdown symbols.
    """
    # First convert [text](url) to text so markdown links don't leak raw syntax
    cleaned_line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Clean images
    cleaned_line = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", cleaned_line)

    # Regex splits by bold, italic, and code markers
    tokens = re.split(r"(\*\*.*?\*\*|\*[^\*]+?\*|`.*?`)", cleaned_line)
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
