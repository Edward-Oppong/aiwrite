from __future__ import annotations

import difflib
import html
import re
from typing import List, Tuple

from antislop.core.types import Diagnostic, DiagnosticSeverity


SEVERITY_STYLES = {
    DiagnosticSeverity.CRITICAL: "background: #fee2e2; color: #7f1d1d; border-bottom: 2px solid #dc2626; border-radius: 3px; padding: 1px 4px; font-weight: 500;",
    DiagnosticSeverity.HIGH: "background: #ffedd5; color: #9a3412; border-bottom: 2px solid #ea580c; border-radius: 3px; padding: 1px 4px; font-weight: 500;",
    DiagnosticSeverity.MEDIUM: "background: #fef9c3; color: #854d0e; border-bottom: 2px solid #ca8a04; border-radius: 3px; padding: 1px 4px;",
    DiagnosticSeverity.LOW: "background: #e0f2fe; color: #075985; border-bottom: 2px solid #0284c7; border-radius: 3px; padding: 1px 4px;",
    DiagnosticSeverity.INFO: "background: #f1f5f9; color: #334155; border-bottom: 1px dashed #64748b; border-radius: 3px; padding: 1px 4px;",
}

SEVERITY_ORDER = {
    DiagnosticSeverity.CRITICAL: 5,
    DiagnosticSeverity.HIGH: 4,
    DiagnosticSeverity.MEDIUM: 3,
    DiagnosticSeverity.LOW: 2,
    DiagnosticSeverity.INFO: 1,
}


def render_inline_highlights(text: str, diagnostics: List[Diagnostic]) -> str:
    """
    Renders the original text with inline colored <mark> highlights for each flagged span.
    Handles overlapping spans by prioritizing higher severity.
    """
    if not text:
        return ""

    # Filter diagnostics with valid character spans inside text
    valid_diags: List[Diagnostic] = []
    text_len = len(text)
    for d in diagnostics:
        start, end = d.span
        if 0 <= start < end <= text_len:
            # Skip spans that cover the entire document (e.g. general burstiness or file-wide rules)
            if start == 0 and end == text_len and text_len > 100:
                continue
            valid_diags.append(d)

    # Sort primarily by start position, then by span length descending
    valid_diags.sort(key=lambda d: (d.span[0], -(d.span[1] - d.span[0])))

    # Resolve overlapping spans: keep non-overlapping intervals
    resolved_intervals: List[Tuple[int, int, Diagnostic]] = []
    current_end = -1

    for d in valid_diags:
        start, end = d.span
        if start >= current_end:
            resolved_intervals.append((start, end, d))
            current_end = end
        else:
            # Overlap: if current has higher severity than previous, replace or skip
            prev_start, prev_end, prev_d = resolved_intervals[-1]
            if SEVERITY_ORDER.get(d.severity, 0) > SEVERITY_ORDER.get(prev_d.severity, 0):
                resolved_intervals[-1] = (prev_start, max(prev_end, end), d)
                current_end = max(prev_end, end)

    # Build the highlighted HTML
    out: List[str] = []
    last_idx = 0

    for start, end, d in resolved_intervals:
        if start > last_idx:
            out.append(html.escape(text[last_idx:start]))

        segment = text[start:end]
        style = SEVERITY_STYLES.get(d.severity, SEVERITY_STYLES[DiagnosticSeverity.INFO])
        title = html.escape(f"[{d.severity.value}] {d.rule_id}: {d.message}")
        suggestion_attr = f" (Suggestion: {d.suggestion})" if d.suggestion else ""
        full_title = html.escape(f"[{d.severity.value}] {d.rule_id}: {d.message}{suggestion_attr}")

        out.append(
            f'<mark style="{style}" title="{full_title}">{html.escape(segment)}</mark>'
        )
        last_idx = end

    if last_idx < text_len:
        out.append(html.escape(text[last_idx:]))

    inner_html = "".join(out)
    return (
        '<div style="font-family: -apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, sans-serif; '
        'font-size: 0.95rem; line-height: 1.8; padding: 1.25rem; background: #ffffff; '
        'border: 1px solid #e2e8f0; border-radius: 8px; color: #1e293b; white-space: pre-wrap; word-break: break-word;">'
        f'{inner_html}'
        '</div>'
    )


def render_diff(original: str, fixed: str) -> str:
    """
    Renders a word-level inline diff between original text and remediated text.
    Red strikethrough for deleted text, green bold for inserted text.
    """
    if not original and not fixed:
        return "<p style='color:#64748b'>No text provided.</p>"
    if original == fixed:
        return (
            '<div style="font-family: -apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, sans-serif; '
            'font-size: 0.95rem; line-height: 1.8; padding: 1.25rem; background: #f8fafc; '
            'border: 1px solid #e2e8f0; border-radius: 8px; color: #15803d;">'
            '✓ No differences found. The text is already fully remediated.'
            '</div>'
        )

    # Tokenize preserving whitespace and punctuation
    orig_tokens = re.findall(r"\S+|\s+", original)
    fixed_tokens = re.findall(r"\S+|\s+", fixed)

    matcher = difflib.SequenceMatcher(None, orig_tokens, fixed_tokens)
    out: List[str] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            segment = "".join(orig_tokens[i1:i2])
            out.append(html.escape(segment))
        elif tag == "delete":
            deleted = "".join(orig_tokens[i1:i2])
            out.append(
                f'<del style="background: #fee2e2; color: #991b1b; text-decoration: line-through; '
                f'border-radius: 2px; padding: 0 2px;">{html.escape(deleted)}</del>'
            )
        elif tag == "insert":
            inserted = "".join(fixed_tokens[j1:j2])
            out.append(
                f'<ins style="background: #dcfce7; color: #166534; text-decoration: none; font-weight: 600; '
                f'border-radius: 2px; padding: 0 2px;">{html.escape(inserted)}</ins>'
            )
        elif tag == "replace":
            deleted = "".join(orig_tokens[i1:i2])
            inserted = "".join(fixed_tokens[j1:j2])
            out.append(
                f'<del style="background: #fee2e2; color: #991b1b; text-decoration: line-through; '
                f'border-radius: 2px; padding: 0 2px;">{html.escape(deleted)}</del>'
                f'<ins style="background: #dcfce7; color: #166534; text-decoration: none; font-weight: 600; '
                f'border-radius: 2px; padding: 0 2px;">{html.escape(inserted)}</ins>'
            )

    diff_html = "".join(out)
    return (
        '<div style="font-family: -apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, sans-serif; '
        'font-size: 0.95rem; line-height: 1.8; padding: 1.25rem; background: #ffffff; '
        'border: 1px solid #e2e8f0; border-radius: 8px; color: #1e293b; white-space: pre-wrap; word-break: break-word;">'
        f'{diff_html}'
        '</div>'
    )
