from __future__ import annotations

import io
import tempfile
from pathlib import Path
from typing import Optional, Tuple


def convert_to_markdown(file_bytes: bytes, filename: str) -> Tuple[str, str]:
    """
    Convert uploaded document bytes to Markdown string.
    Returns (markdown_text, detected_format).
    """
    suffix = Path(filename).suffix.lower()

    if suffix == ".pdf":
        return _pdf_to_markdown(file_bytes), "PDF"
    elif suffix in (".docx", ".doc"):
        return _docx_to_markdown(file_bytes), "DOCX"
    elif suffix == ".md":
        return file_bytes.decode("utf-8", errors="replace"), "Markdown"
    elif suffix == ".txt":
        return file_bytes.decode("utf-8", errors="replace"), "Plain Text"
    elif suffix in (".tex", ".latex"):
        return file_bytes.decode("utf-8", errors="replace"), "LaTeX"
    elif suffix == ".typ":
        return file_bytes.decode("utf-8", errors="replace"), "Typst"
    else:
        # Best-effort UTF-8 decode for other text formats
        return file_bytes.decode("utf-8", errors="replace"), f"Unknown ({suffix})"


def _pdf_to_markdown(file_bytes: bytes) -> str:
    """
    Convert PDF bytes to Markdown using pymupdf4llm, falling back to pymupdf.
    Preserves headings, lists, tables, and structure without crashing on bad allocation.
    """
    try:
        import pymupdf4llm
        import pymupdf

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        try:
            md = pymupdf4llm.to_markdown(tmp_path)
            if md and len(md.strip()) > 400:
                Path(tmp_path).unlink(missing_ok=True)
                return md
        except Exception:
            pass

        # Fallback to robust direct pymupdf extraction with two-column de-interleaving
        doc = pymupdf.open(tmp_path)
        num_pages = len(doc)
        total_images = sum(len(page.get_images()) for page in doc)
        pages = []
        for page in doc:
            blocks = page.get_text("blocks")
            if not blocks:
                continue
            # Column-aware layout sorting to prevent multi-column sentence interleaving
            page_w = page.rect.width
            def _block_sort_key(b):
                center_x = (b[0] + b[2]) / 2.0
                col_idx = 1 if center_x > (page_w * 0.5) else 0
                return (col_idx, round(b[1] / 8.0), b[0])
            sorted_blocks = sorted(blocks, key=_block_sort_key)
            page_text = "\n\n".join(b[4].strip() for b in sorted_blocks if b[4].strip())
            if page_text:
                pages.append(page_text)
        doc.close()
        Path(tmp_path).unlink(missing_ok=True)

        extracted_text = "\n\n".join(pages)
        if len(extracted_text.strip()) < 150 and total_images > 0:
            return (
                f"> [!WARNING]\n"
                f"> **Scanned / Raster PDF Detected ({total_images} image(s) across {num_pages} page(s))**\n\n"
                f"> This document appears to be a scanned image-only PDF without an embedded digital text layer.\n"
                f"> AntiSlop requires selectable text to analyze cadence, burstiness, and rhetorical patterns.\n"
                f"> **Action required:** Please run Optical Character Recognition (OCR) (e.g., Adobe Acrobat 'Recognize Text', `ocrmypdf`, or Apple Preview) to generate a searchable text layer, then re-upload."
            )
        return extracted_text
    except ImportError:
        return "[Error: pymupdf not installed. Run: pip install pymupdf]"
    except Exception as e:
        return f"[PDF conversion error: {e}]"


def _docx_to_markdown(file_bytes: bytes) -> str:
    """
    Convert DOCX bytes to Markdown using mammoth.
    Preserves headings, bold/italic, lists, and tables.
    Suppresses raw inline Base64 data URIs so embedded images/crests
    do not inject millions of characters of binary gibberish into prose.
    """
    try:
        import mammoth

        def _clean_image(image):
            # Replace embedded image with a clean Markdown placeholder, avoiding Base64 dumps
            alt = image.alt_text or "image"
            return [mammoth.html.element("p", {}, [mammoth.html.text(f"<!-- Image: {alt} -->")])]

        result = mammoth.convert_to_markdown(
            io.BytesIO(file_bytes),
            convert_image=_clean_image,
        )
        md = result.value

        if result.messages:
            warnings = "\n".join(f"<!-- Warning: {m.message} -->" for m in result.messages)
            md = warnings + "\n\n" + md

        return md
    except ImportError:
        return "[Error: mammoth not installed. Run: pip install mammoth]"
    except Exception as e:
        return f"[DOCX conversion error: {e}]"
