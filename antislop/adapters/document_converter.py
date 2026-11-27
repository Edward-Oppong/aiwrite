from __future__ import annotations

import html
import html.parser
import io
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Tuple


class _SimpleHTMLToMarkdown(html.parser.HTMLParser):
    """Zero-dependency HTML to clean Markdown converter."""

    def __init__(self):
        super().__init__()
        self.output: list[str] = []
        self.ignored_tags = {"script", "style", "nav", "footer", "header", "aside", "svg", "form", "noscript"}
        self.in_ignored = 0
        self.title = ""
        self.in_title = False
        self.in_h1 = False
        self.in_h2 = False
        self.in_h3 = False
        self.in_li = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]):
        tag = tag.lower()
        if tag in self.ignored_tags:
            self.in_ignored += 1
            return
        if self.in_ignored > 0:
            return

        if tag == "title":
            self.in_title = True
        elif tag == "h1":
            self.output.append("\n\n# ")
            self.in_h1 = True
        elif tag == "h2":
            self.output.append("\n\n## ")
            self.in_h2 = True
        elif tag in ("h3", "h4", "h5", "h6"):
            self.output.append("\n\n### ")
            self.in_h3 = True
        elif tag == "p":
            self.output.append("\n\n")
        elif tag == "br":
            self.output.append("\n")
        elif tag == "li":
            self.output.append("\n- ")
            self.in_li = True
        elif tag == "blockquote":
            self.output.append("\n\n> ")

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if tag in self.ignored_tags:
            self.in_ignored = max(0, self.in_ignored - 1)
            return
        if self.in_ignored > 0:
            return

        if tag == "title":
            self.in_title = False
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote"):
            self.output.append("\n")

    def handle_data(self, data: str):
        if self.in_ignored > 0:
            return
        clean = data.replace("\r", " ")
        if self.in_title:
            self.title += clean
        else:
            self.output.append(clean)

    def get_markdown(self) -> str:
        raw = "".join(self.output)
        # Normalize multiple blank lines to at most two
        text = re.sub(r"\n{3,}", "\n\n", raw).strip()
        # Clean entities
        text = html.unescape(text)
        return text


def fetch_url_to_markdown(url_or_id: str, timeout: float = 12.0) -> Tuple[str, str]:
    """
    Dynamically fetches and ingests content from:
      - arXiv IDs or URLs (e.g., '2401.00000', 'https://arxiv.org/abs/2401.00000')
      - Web pages / blogs / documentation URLs
      - Direct online documents (.pdf, .docx, .txt, .md)
    Returns (markdown_text, detected_source).
    """
    clean_target = url_or_id.strip()

    # 1. Check for arXiv identifier / URL
    arxiv_match = re.search(r"(?:arxiv\.org/(?:abs|pdf)/|arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)", clean_target, re.IGNORECASE)
    if arxiv_match:
        arxiv_id = arxiv_match.group(1)
        api_url = f"http://export.arxiv.org/api/query?id_list={arxiv_id}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "AntiSlop/2.0 Academic Ingest Engine"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
            entry = root.find("atom:entry", ns)
            if entry is not None:
                title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip().replace("\n", " ")
                title = re.sub(r"\s+", " ", title)
                summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
                summary = re.sub(r"\s+", " ", summary)
                published = (entry.findtext("atom:published", default="", namespaces=ns) or "")[:10]
                authors = [a.findtext("atom:name", default="", namespaces=ns) for a in entry.findall("atom:author", ns)]
                authors_str = ", ".join(filter(None, authors)) or "Unknown"

                md_content = (
                    f"# {title}\n\n"
                    f"**Authors:** {authors_str}  \n"
                    f"**Source:** [arXiv:{arxiv_id}](https://arxiv.org/abs/{arxiv_id}) | **Published:** {published}\n\n"
                    f"## Abstract\n\n{summary}\n"
                )
                return md_content, f"arXiv ({arxiv_id})"
        except Exception as e:
            # Fall through to direct HTTP fetch
            pass

    # 2. General HTTP / HTTPS Fetch with size cap (P2 fix: OOM on large pages)
    _MAX_FETCH_BYTES = 1_500_000  # 1.5 MB hard cap

    if not clean_target.startswith(("http://", "https://")):
        clean_target = "https://" + clean_target

    req = urllib.request.Request(
        clean_target,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            content_type = ""
            if hasattr(response, "headers") and hasattr(response.headers, "get"):
                content_type = str(response.headers.get("Content-Type", "")).lower()
            try:
                data = response.read(_MAX_FETCH_BYTES)
            except TypeError:
                data = response.read()
            if len(data) > _MAX_FETCH_BYTES:
                data = data[:_MAX_FETCH_BYTES]

        truncated = len(data) >= _MAX_FETCH_BYTES

        # Direct PDF
        if "application/pdf" in content_type or clean_target.lower().endswith(".pdf"):
            return _pdf_to_markdown(data), "Remote PDF"

        # Direct DOCX
        if "wordprocessingml" in content_type or clean_target.lower().endswith(".docx"):
            return _docx_to_markdown(data), "Remote DOCX"

        # HTML page
        encoding = "utf-8"
        if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset"):
            encoding = response.headers.get_content_charset() or "utf-8"
        elif "charset=" in content_type:
            encoding = content_type.split("charset=")[-1].split(";")[0].strip()

        html_str = data.decode(encoding, errors="replace")

        parser = _SimpleHTMLToMarkdown()
        parser.feed(html_str)
        extracted_md = parser.get_markdown()

        header = f"# Ingested from: {clean_target}\n\n"
        if parser.title.strip():
            header = f"# {parser.title.strip()}\n\n> *Source: [{clean_target}]({clean_target})*\n\n"

        truncation_note = ""
        if truncated:
            truncation_note = (
                "\n\n> [!WARNING]\n"
                "> **Page Truncated at 1.5 MB:** This page is very large. Only the first portion was ingested.\n"
                "> Consider linking to a specific section or using a smaller article.\n\n"
            )

        return header + truncation_note + extracted_md, "Web Page (HTML)"
    except Exception as e:
        raise RuntimeError(f"Could not ingest from URL '{clean_target}': {e}")


def convert_to_markdown(file_bytes: bytes, filename: str) -> Tuple[str, str]:
    """
    Convert uploaded document bytes to Markdown string.
    Returns (markdown_text, detected_format).
    """
    suffix = Path(filename).suffix.lower()

    if suffix == ".pdf":
        return _pdf_to_markdown(file_bytes), "PDF"
    elif suffix == ".docx":
        return _docx_to_markdown(file_bytes), "DOCX"
    elif suffix == ".doc":
        # Legacy binary Word format — mammoth cannot parse it
        return (
            "[Error: Legacy .doc (binary Word 97-2003) format is not supported.]\n\n"
            "**Action required:** Open the file in Microsoft Word or LibreOffice and save it as "
            "**.docx** (Word 2007+ Open XML format), then re-upload.",
            "Unsupported (.doc)",
        )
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
    Uses try/finally to guarantee temp file cleanup even on exception.
    """
    tmp_path: Optional[str] = None
    try:
        import pymupdf4llm
        import pymupdf

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        try:
            md = pymupdf4llm.to_markdown(tmp_path)
            if md and len(md.strip()) > 400:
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
    finally:
        # Always clean up temp file, even on exception (P0 fix: temp file leak)
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass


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
        # Unescape mammoth's over-eager Markdown backslash escapes (e.g., \-, \_, \., \(, \), \[, \])
        # so downstream regex matchers see clean prose & intact delimiters (<|im_start|>, fast-paced, 94.6%)
        md = re.sub(r"\\([.\-_*\[\]()<>#+!~`])", r"\1", md)

        if result.messages:
            warnings = "\n".join(f"<!-- Warning: {m.message} -->" for m in result.messages)
            md = warnings + "\n\n" + md

        return md
    except ImportError:
        return "[Error: mammoth not installed. Run: pip install mammoth]"
    except Exception as e:
        return f"[DOCX conversion error: {e}]"
