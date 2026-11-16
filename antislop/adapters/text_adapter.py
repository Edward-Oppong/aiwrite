from __future__ import annotations

import re


def mask_markdown_code_spans(text: str) -> str:
    """
    Masks code blocks (```...```) and inline code spans (`...`) in Markdown
    by replacing them with blank whitespace while strictly preserving character offsets.
    
    This ensures documentation quoting AI words (e.g. 'We block `delve`')
    is not falsely penalized, while maintaining exact span offsets for diagnostics.
    """
    # 1. Mask fenced code blocks: ```...```
    def _mask_fenced(match: re.Match) -> str:
        s = match.group(0)
        # Preserve newlines so line numbers don't shift
        lines = s.split("\n")
        masked_lines = [" " * len(line) for line in lines]
        return "\n".join(masked_lines)

    masked = re.sub(r"```[\s\S]*?```", _mask_fenced, text)

    # 2. Mask inline code: `...`
    masked = re.sub(r"`[^`\n]+`", lambda m: " " * len(m.group(0)), masked)

    return masked
