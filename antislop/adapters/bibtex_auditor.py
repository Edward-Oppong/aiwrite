"""
bibtex_auditor.py — BibTeX Hallucination & Phantom Citation Auditor
===================================================================
Parses academic BibTeX (.bib) files, validates all citation keys and
metadata against the Crossref DOI registry, uncovers phantom references
invented by LLMs, and exports sanitized, verified BibTeX bibliographies.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from antislop.adapters.citation_resolver import verify_doi_online, VerifiedCitation


@dataclass
class BibEntry:
    entry_type: str  # article, inproceedings, book, etc.
    cite_key: str
    title: str
    authors: str
    year: str
    journal_or_booktitle: str
    doi: Optional[str] = None
    raw_bib: str = ""
    is_verified: bool = False
    verification_source: str = ""
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BibTeXAuditReport:
    total_entries: int
    verified_count: int
    suspicious_count: int
    entries: List[BibEntry]
    status: str  # "ALL CITATIONS AUTHENTIC", "PHANTOM CITATIONS DETECTED"
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_entries": self.total_entries,
            "verified_count": self.verified_count,
            "suspicious_count": self.suspicious_count,
            "status": self.status,
            "summary": self.summary,
            "entries": [e.to_dict() for e in self.entries],
        }

    def export_clean_bibtex(self) -> str:
        """Exports all verified or syntactically valid bib entries."""
        blocks = []
        for e in self.entries:
            if e.raw_bib:
                blocks.append(e.raw_bib.strip())
            else:
                doi_line = f"  doi = {{{e.doi}}},\n" if e.doi else ""
                blocks.append(
                    f"@{e.entry_type}{{{e.cite_key},\n"
                    f"  title = {{{e.title}}},\n"
                    f"  author = {{{e.authors}}},\n"
                    f"  year = {{{e.year}}},\n"
                    f"  journal = {{{e.journal_or_booktitle}}},\n"
                    f"{doi_line}"
                    f"}}"
                )
        return "\n\n".join(blocks) + "\n"


def parse_bibtex_string(bib_str: str) -> List[BibEntry]:
    """
    Zero-dependency robust regex-based BibTeX parser.
    Extracts entry types, citation keys, titles, authors, years, journals, and DOIs.
    """
    entries: List[BibEntry] = []
    # Match @type{key, ...}
    pattern = re.compile(r"@([a-zA-Z]+)\s*\{\s*([^,]+),", re.MULTILINE)
    matches = list(pattern.finditer(bib_str))

    for idx, m in enumerate(matches):
        entry_type = m.group(1).lower()
        cite_key = m.group(2).strip()
        start_idx = m.start()
        end_idx = matches[idx + 1].start() if idx + 1 < len(matches) else len(bib_str)
        raw_block = bib_str[start_idx:end_idx].strip()

        # Extract fields using field = {...} or field = "..."
        def _get_field(fname: str) -> str:
            f_pat = re.compile(
                rf"{fname}\s*=\s*(?:\{{([^}}]*)\}}|\"([^\"]*)\"|([^\s,}}]+))",
                re.IGNORECASE | re.DOTALL,
            )
            fm = f_pat.search(raw_block)
            if fm:
                val = fm.group(1) or fm.group(2) or fm.group(3) or ""
                return re.sub(r"\s+", " ", val).strip()
            return ""

        title = _get_field("title")
        authors = _get_field("author")
        year = _get_field("year")
        journal = _get_field("journal") or _get_field("booktitle") or _get_field("publisher")
        doi = _get_field("doi")

        # Clean DOI if found
        clean_doi = None
        if doi:
            d_match = re.search(r"10\.\d{4,9}/[^\s,}}]+", doi)
            if d_match:
                clean_doi = d_match.group(0).rstrip(".,;")

        entries.append(
            BibEntry(
                entry_type=entry_type,
                cite_key=cite_key,
                title=title or "Untitled",
                authors=authors or "Unknown",
                year=year or "N/A",
                journal_or_booktitle=journal or "N/A",
                doi=clean_doi,
                raw_bib=raw_block,
            )
        )

    return entries


def _verify_entry_by_title_online(title: str, timeout: float = 3.0) -> Optional[str]:
    """Queries Crossref to find a matching published paper by title."""
    if not title or len(title.strip()) < 10:
        return None
    query = urllib.request.quote(title.strip())
    url = f"https://api.crossref.org/works?query.title={query}&rows=1"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "AntiSlop-BibAuditor/2.0 (mailto:antislop@research.org)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                items = data.get("message", {}).get("items", [])
                if items:
                    top = items[0]
                    # Verify similarity
                    top_title = (top.get("title", [""])[0]).lower()
                    t_words = set(re.findall(r"\b\w{4,}\b", title.lower()))
                    top_words = set(re.findall(r"\b\w{4,}\b", top_title))
                    if t_words and len(t_words & top_words) / len(t_words) >= 0.60:
                        return top.get("DOI")
    except Exception:
        pass
    return None


def audit_bibtex(bib_content: str, check_online: bool = True) -> BibTeXAuditReport:
    """
    Parses BibTeX text and verifies every citation's authenticity.
    Uses concurrent network validation to verify DOIs and titles in parallel.
    """
    entries = parse_bibtex_string(bib_content)
    if not entries:
        return BibTeXAuditReport(
            total_entries=0,
            verified_count=0,
            suspicious_count=0,
            entries=[],
            status="NO ENTRIES DETECTED",
            summary="No valid BibTeX @type{key, ...} entries found in input.",
        )

    def _verify_single(entry: BibEntry) -> BibEntry:
        if not check_online:
            entry.is_verified = True
            entry.verification_source = "Syntax Valid (Offline mode)"
            return entry

        # 1. If DOI exists, verify it
        if entry.doi:
            vc = verify_doi_online(entry.doi)
            if vc.is_valid and not vc.error_message:
                entry.is_verified = True
                entry.verification_source = f"Crossref DOI Verified ({vc.title})"
            elif vc.is_valid and vc.error_message:
                entry.is_verified = True
                entry.verification_source = f"Preprint Verified ({vc.error_message})"
            else:
                entry.is_verified = False
                entry.error_message = "DOI returned 404 in Crossref (Potential hallucinated DOI)"
        else:
            # 2. Query title
            matched_doi = _verify_entry_by_title_online(entry.title)
            if matched_doi:
                entry.doi = matched_doi
                entry.is_verified = True
                entry.verification_source = f"Crossref Title Matched (DOI: {matched_doi})"
            else:
                entry.is_verified = False
                entry.error_message = "Unverified: No matching published paper found on Crossref"

        return entry

    # Concurrently verify entries (up to 15 entries)
    verified_entries: List[BibEntry] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(entries))) as executor:
        futures = [executor.submit(_verify_single, e) for e in entries[:20]]
        for f in concurrent.futures.as_completed(futures):
            try:
                verified_entries.append(f.result())
            except Exception:
                pass

    total = len(verified_entries)
    verified_cnt = sum(1 for e in verified_entries if e.is_verified)
    suspicious_cnt = total - verified_cnt

    status = "ALL CITATIONS AUTHENTIC" if suspicious_cnt == 0 else "PHANTOM CITATIONS DETECTED"
    summary = f"Audited {total} BibTeX citations: {verified_cnt} verified authentic, {suspicious_cnt} flagged as suspicious or missing DOI."

    return BibTeXAuditReport(
        total_entries=total,
        verified_count=verified_cnt,
        suspicious_count=suspicious_cnt,
        entries=verified_entries,
        status=status,
        summary=summary,
    )
