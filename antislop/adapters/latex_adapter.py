"""
latex_adapter.py — LaTeX (.tex) and Typst (.typ) Scientific Prose Masker
========================================================================
Masks mathematical environments, citations, labels, and macro commands in
scientific research papers (LaTeX & Typst) while preserving exact character
offsets and human prose.

Prevents mathematical equations and BibTeX citations from polluting word
counts, sentence tokenizer, burstiness, and readability scores.
"""

from __future__ import annotations

import re


def mask_latex_and_typst(text: str) -> str:
    """
    Masks LaTeX and Typst non-prose elements with whitespace,
    preserving exact character offsets for diagnostics and line numbering.
    """
    masked = text

    # 1. LaTeX Comments: % ...
    masked = re.sub(r"(?<!\\)%.*$", lambda m: " " * len(m.group(0)), masked, flags=re.MULTILINE)

    # 2. LaTeX Display Math Environments: \begin{equation}...\end{equation}, \begin{align}...\end{align}, etc.
    math_envs = r"equation\*?|align\*?|gather\*?|multline\*?|matrix\*?|bmatrix\*?|pmatrix\*?|split"
    env_pattern = rf"\\begin\{{({math_envs})\}}[\s\S]*?\\end\{{\1\}}"
    masked = re.sub(env_pattern, lambda m: " " * len(m.group(0)), masked)

    # 3. LaTeX Display Math: \[ ... \] and $$ ... $$
    masked = re.sub(r"\\\[[\s\S]*?\\\]", lambda m: " " * len(m.group(0)), masked)
    masked = re.sub(r"\$\$[\s\S]*?\$\$", lambda m: " " * len(m.group(0)), masked)

    # 4. LaTeX Inline Math: $ ... $ (handling non-escaped dollar signs)
    masked = re.sub(r"(?<!\\)\$[^\$\n]+?\$", lambda m: " " * len(m.group(0)), masked)

    # 5. LaTeX Citations, References & Labels: \cite{...}, \citep{...}, \citet{...}, \ref{...}, \label{...}
    cite_pattern = r"\\(?:cite[a-z]*|ref|pageref|label|eqref|autoref)\{[^\}\n]+\}"
    masked = re.sub(cite_pattern, lambda m: " " * len(m.group(0)), masked)

    # 6. LaTeX Preamble Commands: \documentclass[...]{...}, \usepackage[...]{...}
    preamble_pattern = r"\\(?:documentclass|usepackage|bibliographystyle|bibliography)(?:\[[^\]\n]*\])?\{[^\}\n]+\}"
    masked = re.sub(preamble_pattern, lambda m: " " * len(m.group(0)), masked)

    # 7. Typst Math: $...$ and #math environments
    masked = re.sub(r"#cite\([^\)\n]+\)", lambda m: " " * len(m.group(0)), masked)
    masked = re.sub(r"#figure\([^\)\n]+\)", lambda m: " " * len(m.group(0)), masked)

    return masked
