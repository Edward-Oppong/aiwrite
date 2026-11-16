from __future__ import annotations

import re
from typing import Optional, Set

# Literal / physical contexts where words like "delve" or "tapestry" are factual, not slop
LITERAL_EXEMPTIONS = [
    # Literal archaeology / physical digging: "delve into the cave/earth/ground/soil/cavern"
    (r"\bdelve(?:s|d|ing)?\s+into\s+(?:the\s+)?(?:cave|cavern|earth|ground|soil|mine|depths|trench|abyss)\b", "delve"),
    # Legal document context: "last will and testament", "testamentary trust"
    (r"\b(?:last\s+will\s+and\s+testament|testamentary|new\s+testament|old\s+testament)\b", "testament"),
    # Textile / literal weaving context: "woven tapestry", "tapestry of silk/wool/threads"
    (r"\b(?:woven|wool|silk|fabric|cotton|embroidery|threads?|cloth)\s+(?:tapestry|tapestries)\b", "tapestry"),
    # Literal navigation / marine: "navigate the ship/vessel/river/channel/waters"
    (r"\bnavigat(?:e|ed|ing|es)\s+(?:the\s+)?(?:ship|vessel|boat|river|channel|waters|ocean|sea|straits)\b", "navigate"),
    # Mechanical / physics leverage: "leverage of the lever/fulcrum/pulley/torque"
    (r"\b(?:mechanical|fulcrum|lever|torque|arm|pulley)\s+leverage\b", "leverage"),
    # Financial M&A / legal synergy: "synergies of the merger/acquisition" with concrete dollars
    (r"\b(?:cost|revenue|tax)\s+synergies?\s+of\s+\$?\d+", "synergy"),
]


class ContextGuard:
    """
    Context-Aware Disambiguation Guard.
    Prevents false positives when words that are often AI clichés are used
    in their literal, legal, scientific, or physical sense.
    """

    def __init__(self):
        self.compiled_exemptions = [
            (re.compile(pattern, re.IGNORECASE), keyword)
            for pattern, keyword in LITERAL_EXEMPTIONS
        ]

    def is_exempt(self, text: str, match_span: tuple[int, int]) -> bool:
        """
        Inspects the surrounding window of the match to check if it matches
        a known literal, legal, or physical exemption pattern.
        """
        start, end = match_span
        # Window of 100 characters before and after
        window_start = max(0, start - 100)
        window_end = min(len(text), end + 100)
        window = text[window_start:window_end]

        for regex, _ in self.compiled_exemptions:
            if regex.search(window):
                return True
        return False
