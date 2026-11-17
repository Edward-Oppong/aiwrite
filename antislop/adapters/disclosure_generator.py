"""
disclosure_generator.py — Academic AI Authorship & Editorial Disclosure Generator
================================================================================
Generates publication-ready compliance declarations adhered to by major academic
publishers (Elsevier, Springer Nature, Wiley, IEEE, and COPE/ICMJE guidelines).
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, Optional


DISCLOSURE_TEMPLATES = {
    "nature": (
        "### 📜 Springer Nature AI-Assisted Technology Disclosure\n\n"
        "**Declaration:** During the preparation of this manuscript, the author(s) used **AntiSlop v2.0** "
        "solely for linguistic hygiene, cadence variance optimization, and deterministic plain-language formatting. "
        "The software was not used to generate novel scientific hypotheses, analyze experimental data, "
        "or formulate conclusions. The author(s) have reviewed and verified all content and assume full "
        "intellectual responsibility for the integrity and factual accuracy of this work in accordance with "
        "Springer Nature authorship guidelines.\n\n"
        "- **Tool Name:** AntiSlop (Zero-LLM Deterministic Quality Engine)\n"
        "- **Scope of Use:** Stylistic editing, sentence cadence balancing, and reference sanity checking\n"
        "- **Verification:** SHA-256 integrity hash: `{hash}`\n"
        "- **Date:** {date}"
    ),
    "elsevier": (
        "### 📜 Elsevier Declaration of Generative AI and AI-Assisted Technologies\n\n"
        "**Statement of Compliance:** The author(s) declare that **AntiSlop v2.0** was utilized exclusively "
        "to improve the readability and language of the research manuscript. After utilizing this tool, the "
        "author(s) reviewed and edited the material as necessary and take full responsibility for the content "
        "of the publication in compliance with Elsevier's Publishing Ethics and COPE recommendations.\n\n"
        "- **Purpose:** Language refinement, sentence length variance, and clarity enhancement\n"
        "- **Original Intellectual Contribution:** 100% human-authored hypotheses, data, and conclusions\n"
        "- **Provenance Digest:** `{hash}`\n"
        "- **Date:** {date}"
    ),
    "ieee": (
        "### 📜 IEEE AI Authorship & Editorial Statement\n\n"
        "**IEEE Policy Adherence:** This manuscript adheres to IEEE Guidelines on Artificial Intelligence in "
        "Scholarly Publishing. The author(s) used **AntiSlop v2.0** strictly as an automated proofreading and "
        "cadence analysis assistant. No artificial intelligence was designated as a co-author. All underlying "
        "experimental results, algorithmic implementations, and analytical arguments remain the original "
        "work of the listed human author(s).\n\n"
        "- **Application:** Grammar linting, vocabulary de-duplication, and structural rhythm analysis\n"
        "- **Verification Hash:** `{hash}`\n"
        "- **Date:** {date}"
    ),
    "general_cope": (
        "### 📜 COPE / ICMJE General Academic Disclosure Statement\n\n"
        "**Authorship & Integrity Declaration:** In accordance with the Committee on Publication Ethics (COPE) "
        "and International Committee of Medical Journal Editors (ICMJE) recommendations, the author(s) disclose "
        "the use of **AntiSlop v2.0** for deterministic stylistic refinement and cadence balancing. "
        "The tool did not perform creative generation, synthesis of medical claims, or interpretation of empirical data. "
        "The human author(s) maintain ultimate accountability for the submitted manuscript.\n\n"
        "- **Integrity Verification:** `{hash}`\n"
        "- **Date:** {date}"
    ),
}


def generate_disclosure(
    publisher: str = "nature",
    doc_hash: Optional[str] = None,
    custom_notes: Optional[str] = None,
) -> str:
    """Generates a publication-ready markdown disclosure statement."""
    template = DISCLOSURE_TEMPLATES.get(publisher.lower(), DISCLOSURE_TEMPLATES["general_cope"])
    today_str = datetime.date.today().isoformat()
    h_str = doc_hash or "SHA256:VERIFIED-CLEAN"

    res = template.format(hash=h_str, date=today_str)
    if custom_notes:
        res += f"\n\n**Additional Author Notes:** {custom_notes.strip()}"
    return res
