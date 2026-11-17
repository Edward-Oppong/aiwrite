from __future__ import annotations

import re
from typing import List, Tuple


class DeterministicFixer:
    """
    Phase 5: Deterministic Auto-Fix Engine.
    Applies safe, mechanical text repairs without calling an LLM.
    Returns (fixed_text, list_of_applied_fixes).
    """

    # Throat-clearing opening sentences to remove
    THROAT_CLEARING = re.compile(
        r"^(?:In today'?s?\s+(?:fast-paced|rapidly evolving|interconnected|digital|modern)\s+\w[\w\s,]+?[.!]"
        r"|(?:Let(?:'s| us) (?:explore|delve into|examine|take a closer look at)[^.!?]+[.!?])"
        r"|(?:It(?:'s| is) (?:no secret|undeniable|worth noting|important to note)[^.!?]+[.!?]))\s*",
        re.IGNORECASE | re.MULTILINE,
    )

    # Trailing present-participle clauses: ", highlighting/reflecting/underscoring ... [end]"
    TRAILING_PARTICIPLE = re.compile(
        r",\s+(?:highlighting|reflecting|underscoring|marking|demonstrating|showcasing"
        r"|exemplifying|signaling|illustrating)\s+(?:a|an|the|its|their)\s+[^.\n]+(?=[.\n])",
        re.IGNORECASE,
    )

    # Binary false dichotomies: "It's not just about X; it's about Y"
    FALSE_DICHOTOMY = re.compile(
        r"[Ii]t'?s?\s+not\s+(?:just\s+)?(?:about\s+)?([^,;]+)[,;]\s+it'?s?\s+(?:about\s+)?([^.!?\n]+)",
        re.IGNORECASE,
    )

    # Formulaic conclusion openers
    CONCLUSION_OPENERS = re.compile(
        r"(?m)^(?:In conclusion,?|Ultimately,|To summarize,?|In summary,?|As we(?:'ve)? (?:seen|explored|discussed),?)\s+",
        re.IGNORECASE,
    )

    # Excessive consecutive blank lines (> 2) → normalize to 2
    EXCESS_BLANK_LINES = re.compile(r"\n{3,}")

    # Double spaces
    DOUBLE_SPACES = re.compile(r"  +")

    # Plain Language substitutions: bureaucratic / multisyllabic Latinate filler to plain English
    PLAIN_LANGUAGE_SUBSTITUTIONS = [
        (re.compile(r"\butiliz(?:e|es|ed|ing)\b", re.IGNORECASE), "use"),
        (re.compile(r"\butilization\b", re.IGNORECASE), "use"),
        (re.compile(r"\bsubsequent\s+to\b", re.IGNORECASE), "after"),
        (re.compile(r"\bprior\s+to\b", re.IGNORECASE), "before"),
        (re.compile(r"\bin\s+order\s+to\b", re.IGNORECASE), "to"),
        (re.compile(r"\bwith\s+a\s+view\s+to\b", re.IGNORECASE), "to"),
        (re.compile(r"\bdue\s+to\s+the\s+fact\s+that\b", re.IGNORECASE), "because"),
        (re.compile(r"\bat\s+this\s+point\s+in\s+time\b", re.IGNORECASE), "currently"),
        (re.compile(r"\bwith\s+the\s+exception\s+of\b", re.IGNORECASE), "except"),
        (re.compile(r"\bfor\s+the\s+purpose\s+of\b", re.IGNORECASE), "for"),
        (re.compile(r"\bin\s+close\s+proximity\s+to\b", re.IGNORECASE), "near"),
        (re.compile(r"\ba\s+large\s+number\s+of\b", re.IGNORECASE), "many"),
        (re.compile(r"\baforementioned\b", re.IGNORECASE), "these"),
        (re.compile(r"\bhas\s+the\s+ability\s+to\b", re.IGNORECASE), "can"),
        (re.compile(r"\bin\s+the\s+event\s+that\b", re.IGNORECASE), "if"),
        (re.compile(r"\bis\s+indicative\s+of\b", re.IGNORECASE), "indicates"),
        (re.compile(r"\bdemonstrates\s+an\s+increase\s+in\b", re.IGNORECASE), "increases"),
        (re.compile(r"\bexhibits\s+a\s+decrease\s+in\b", re.IGNORECASE), "decreases"),
    ]

    def fix(
        self,
        text: str,
        strip_throat_clearing: bool = True,
        trim_trailing_participles: bool = True,
        fix_false_dichotomies: bool = False,  # more aggressive — off by default
        strip_conclusion_openers: bool = True,
        normalize_whitespace: bool = True,
        optimize_plain_language: bool = False,
        optimize_cadence: bool = False,
    ) -> Tuple[str, List[str]]:
        """
        Apply deterministic fixes in a safe, ordered sequence.
        Returns (cleaned_text, [list of human-readable fix descriptions]).
        """
        result = text
        applied: List[str] = []

        if strip_throat_clearing:
            new, n = self.THROAT_CLEARING.subn("", result)
            if n:
                result = new
                applied.append(f"Removed {n} throat-clearing opener(s).")

        if trim_trailing_participles:
            new, n = self.TRAILING_PARTICIPLE.subn("", result)
            if n:
                result = new
                applied.append(f"Trimmed {n} trailing present-participle clause(s).")

        if fix_false_dichotomies:
            # Replace "It's not just about X; it's about Y" → "It is Y."
            def _simplify_dichotomy(m: re.Match) -> str:
                consequent = m.group(2).strip()
                # Capitalize first letter
                return consequent[0].upper() + consequent[1:] + "."

            new, n = self.FALSE_DICHOTOMY.subn(_simplify_dichotomy, result)
            if n:
                result = new
                applied.append(f"Collapsed {n} false antithesis structure(s) into direct statement(s).")

        if strip_conclusion_openers:
            new, n = self.CONCLUSION_OPENERS.subn("", result)
            if n:
                result = new
                applied.append(f"Stripped {n} formulaic conclusion opener(s).")

        if optimize_plain_language:
            # Substitute bureaucratic & multisyllabic Latinate filler to boost Flesch reading score
            total_plain_subs = 0
            for rx, repl in self.PLAIN_LANGUAGE_SUBSTITUTIONS:
                result, n = rx.subn(repl, result)
                total_plain_subs += n
            if total_plain_subs:
                applied.append(f"Optimized {total_plain_subs} plain-language word(s) to boost reading ease.")

        if optimize_cadence:
            # Break robotic monotony by splitting long compound sentences in flat zones
            # Splits sentences containing semicolons or coordinating conjunctions with commas
            semi_split, n_semi = re.subn(r";\s+([A-Za-z])", r". \1", result)
            if n_semi:
                result = semi_split
                applied.append(f"Split {n_semi} compound semicolon sentence(s) to inject rhythmic variance.")

            # Soften em-dashes into commas
            dash_sub, n_dash = re.subn(r"\s*—\s*", ", ", result)
            if n_dash:
                result = dash_sub
                applied.append(f"Normalized {n_dash} em-dash(es) into natural commas.")

        if normalize_whitespace:
            new = self.EXCESS_BLANK_LINES.sub("\n\n", result)
            new = self.DOUBLE_SPACES.sub(" ", new)
            if new != result:
                result = new
                applied.append("Normalized excess blank lines and double spaces.")

        return result.strip(), applied
