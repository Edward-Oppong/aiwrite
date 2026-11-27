from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Set, Tuple

from antislop.core.config import UnicodeConfig
from antislop.core.types import Diagnostic, DiagnosticSeverity


# Unicode script ranges where ZWNJ / ZWJ are linguistically essential:
# Arabic/Persian/Urdu: U+0600 - U+06FF, U+0750 - U+077F, U+FB50 - U+FDFF, U+FE70 - U+FEFF
# Indic scripts (Devanagari, Bengali, Gurmukhi, Gujarati, Oriya, Tamil, Telugu, Kannada, Malayalam, Sinhala): U+0900 - U+0DFF
RE_ARABIC_INDIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff\u0900-\u0dff]")

# Emojis and variation selectors:
RE_EMOJI_OR_MODIFIER = re.compile(
    r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F]"
)


class UnicodeSanitizer:
    """
    Layer 0: Ingestion & Unicode Hygiene.
    Detects invisible characters, agent delimiters, and formatting leaks.
    Safely preserves ZWJ for emojis and ZWNJ for Arabic/Persian/Indic scripts.
    """

    def __init__(self, config: UnicodeConfig | None = None):
        self.config = config or UnicodeConfig()
        self.delimiters = self._load_delimiters()

    def _load_delimiters(self) -> Dict[str, List[str]]:
        ruleset_path = Path(__file__).resolve().parent.parent / "rulesets" / "agent_delimiters.json"
        if not ruleset_path.exists():
            return {}
        try:
            with open(ruleset_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            delims = {}
            for item in data.get("delimiters", []):
                delims[item["provider"]] = item["tokens"]
            self.fullwidth_map = data.get("fullwidth_punctuation", {})
            return delims
        except Exception:
            return {}

    def sanitize(self, text: str) -> Tuple[str, List[Diagnostic]]:
        diagnostics: List[Diagnostic] = []
        cleaned = text

        # 1. Clean spaces (NBSP, narrow NBSP) before NFKC collapses them
        if self.config.replace_nbsp:
            cleaned, space_diags = self._clean_spaces(cleaned)
            diagnostics.extend(space_diags)

        if self.config.normalize_nfkc:
            # Normalize to canonical composition
            normalized = unicodedata.normalize("NFKC", cleaned)
            if normalized != cleaned:
                diagnostics.append(
                    Diagnostic(
                        layer="unicode",
                        rule_id="NFKC_NORMALIZED",
                        message="Applied Unicode NFKC normalization for compatibility.",
                        severity=DiagnosticSeverity.INFO,
                        span=(0, len(text)),
                    )
                )
                cleaned = normalized

        # 2. Detect and strip Agent Delimiters (OpenAI, Claude, Gemini, DeepSeek)
        if self.config.filter_agent_tokens:
            cleaned, delim_diags = self._clean_agent_delimiters(cleaned)
            diagnostics.extend(delim_diags)

        # 3. Clean full-width punctuation in English/Latin blocks
        if self.config.fix_fullwidth_punct:
            cleaned, punct_diags = self._clean_fullwidth_punctuation(cleaned)
            diagnostics.extend(punct_diags)

        # 4. Safe Zero-width character cleanup
        if self.config.strip_zero_width:
            cleaned, zw_diags = self._clean_zero_width(cleaned)
            diagnostics.extend(zw_diags)

        # 5. Detect and normalize mixed-script homoglyph evasion (Cyrillic lookalikes in Latin words)
        cleaned, homo_diags = self._clean_homoglyphs(cleaned)
        diagnostics.extend(homo_diags)

        return cleaned, diagnostics

    def _clean_agent_delimiters(self, text: str) -> Tuple[str, List[Diagnostic]]:
        diags: List[Diagnostic] = []
        result = text
        for provider, tokens in self.delimiters.items():
            for token in tokens:
                # Escape for regex if needed
                pattern = re.escape(token)
                for match in re.finditer(pattern, result):
                    diags.append(
                        Diagnostic(
                            layer="unicode",
                            rule_id=f"AGENT_DELIMITER_{provider.upper()}",
                            message=f"Leaked agent token detected: '{token}' ({provider}).",
                            severity=DiagnosticSeverity.CRITICAL,
                            span=match.span(),
                            match_text=match.group(0),
                            suggestion="Remove internal prompt delimiter.",
                        )
                    )
                result = re.sub(pattern, "", result)
        return result, diags

    def _clean_fullwidth_punctuation(self, text: str) -> Tuple[str, List[Diagnostic]]:
        diags: List[Diagnostic] = []
        chars = list(text)
        modified = False

        for i, ch in enumerate(chars):
            if ch in getattr(self, "fullwidth_map", {}):
                # Check surrounding context: if adjacent to ASCII characters, convert to ASCII
                prev_ch = chars[i - 1] if i > 0 else ""
                next_ch = chars[i + 1] if i < len(chars) - 1 else ""
                if (prev_ch.isascii() and prev_ch.isalnum()) or (next_ch.isascii() and next_ch.isalnum()):
                    ascii_equiv = self.fullwidth_map[ch]
                    diags.append(
                        Diagnostic(
                            layer="unicode",
                            rule_id="FULLWIDTH_PUNCTUATION_LEAK",
                            message=f"Full-width punctuation '{ch}' (U+{ord(ch):04X}) detected in Latin context.",
                            severity=DiagnosticSeverity.MEDIUM,
                            span=(i, i + 1),
                            match_text=ch,
                            suggestion=f"Replace with '{ascii_equiv}'",
                        )
                    )
                    chars[i] = ascii_equiv
                    modified = True

        return "".join(chars) if modified else text, diags

    def _clean_spaces(self, text: str) -> Tuple[str, List[Diagnostic]]:
        diags: List[Diagnostic] = []
        chars = list(text)
        modified = False

        for i, ch in enumerate(chars):
            if ch in ("\u00a0", "\u202f", "\u2009", "\u200a"):
                diags.append(
                    Diagnostic(
                        layer="unicode",
                        rule_id="NON_STANDARD_WHITESPACE",
                        message=f"Non-standard space (U+{ord(ch):04X}) detected; common in web UI copy-paste.",
                        severity=DiagnosticSeverity.LOW,
                        span=(i, i + 1),
                        match_text=ch,
                        suggestion="Replace with standard ASCII space.",
                    )
                )
                chars[i] = " "
                modified = True

        return "".join(chars) if modified else text, diags

    def _clean_zero_width(self, text: str) -> Tuple[str, List[Diagnostic]]:
        """
        Safely strips zero-width spaces (\u200B, \uFEFF, \u2060), while
        preserving ZWJ (\u200D) in emoji sequences and ZWNJ (\u200C) in Arabic/Indic scripts.
        """
        diags: List[Diagnostic] = []
        chars = list(text)
        keep_mask = [True] * len(chars)
        modified = False

        for i, ch in enumerate(chars):
            # 1. Unconditional zero-width & invisible soft-hyphen slop tokens
            if ch in ("\u200b", "\ufeff", "\u2060", "\u00ad"):
                diags.append(
                    Diagnostic(
                        layer="unicode",
                        rule_id="ZERO_WIDTH_TOKEN",
                        message=f"Invisible token U+{ord(ch):04X} detected.",
                        severity=DiagnosticSeverity.HIGH,
                        span=(i, i + 1),
                        match_text=ch,
                        suggestion="Remove invisible token.",
                    )
                )
                keep_mask[i] = False
                modified = True
                continue

            # 2. ZWJ (U+200D) - keep if between emoji characters
            if ch == "\u200d":
                prev_ch = chars[i - 1] if i > 0 else ""
                next_ch = chars[i + 1] if i < len(chars) - 1 else ""
                is_emoji_zwj = (
                    self.config.preserve_emoji_zwj
                    and bool(RE_EMOJI_OR_MODIFIER.search(prev_ch))
                    and bool(RE_EMOJI_OR_MODIFIER.search(next_ch))
                )
                is_indic_zwj = (
                    self.config.preserve_arabic_indic_zwnj
                    and bool(RE_ARABIC_INDIC.search(prev_ch))
                    and bool(RE_ARABIC_INDIC.search(next_ch))
                )

                if not (is_emoji_zwj or is_indic_zwj):
                    diags.append(
                        Diagnostic(
                            layer="unicode",
                            rule_id="SUSPICIOUS_ZWJ",
                            message="Zero-Width Joiner (U+200D) detected outside of emoji or Indic script sequence.",
                            severity=DiagnosticSeverity.HIGH,
                            span=(i, i + 1),
                            match_text=ch,
                            suggestion="Remove invisible joiner.",
                        )
                    )
                    keep_mask[i] = False
                    modified = True

            # 3. ZWNJ (U+200C) - keep if in Arabic/Persian/Urdu/Indic scripts
            if ch == "\u200c":
                prev_ch = chars[i - 1] if i > 0 else ""
                next_ch = chars[i + 1] if i < len(chars) - 1 else ""
                is_linguistic_zwnj = (
                    self.config.preserve_arabic_indic_zwnj
                    and (bool(RE_ARABIC_INDIC.search(prev_ch)) or bool(RE_ARABIC_INDIC.search(next_ch)))
                )

                if not is_linguistic_zwnj:
                    diags.append(
                        Diagnostic(
                            layer="unicode",
                            rule_id="SUSPICIOUS_ZWNJ",
                            message="Zero-Width Non-Joiner (U+200C) detected outside of Arabic/Persian/Indic context.",
                            severity=DiagnosticSeverity.HIGH,
                            span=(i, i + 1),
                            match_text=ch,
                            suggestion="Remove invisible non-joiner.",
                        )
                    )
                    keep_mask[i] = False
                    modified = True

        if not modified:
            return text, diags

        filtered_text = "".join(ch for i, ch in enumerate(chars) if keep_mask[i])
        return filtered_text, diags

    def _clean_homoglyphs(self, text: str) -> Tuple[str, List[Diagnostic]]:
        """
        Detects adversarial homoglyphs (e.g. Cyrillic lookalikes inserted into Latin words)
        to prevent regex circumvention, and normalizes them back to Latin ASCII.
        """
        homoglyph_map = {
            "а": "a", "с": "c", "е": "e", "о": "o", "р": "p", "ѕ": "s", "х": "x", "у": "y", "і": "i", "ј": "j",
            "А": "A", "В": "B", "С": "C", "Е": "E", "Н": "H", "І": "I", "Ј": "J", "К": "K", "М": "M", "О": "O",
            "Р": "P", "Т": "T", "Х": "X", "У": "Y",
        }
        diags: List[Diagnostic] = []
        result = text

        # Find words that mix Latin ASCII with Cyrillic lookalikes
        word_pattern = re.compile(r"\b[\w\u0400-\u04ff]+\b")
        for match in word_pattern.finditer(text):
            word = match.group(0)
            has_latin = any("a" <= ch.lower() <= "z" for ch in word)
            homos_in_word = [ch for ch in word if ch in homoglyph_map]

            if has_latin and homos_in_word:
                # Mixed-script word detected — classic adversarial evasion technique!
                fixed_word = "".join(homoglyph_map.get(ch, ch) for ch in word)
                diags.append(
                    Diagnostic(
                        layer="unicode",
                        rule_id="HOMOGLYPH_EVASION_ATTEMPT",
                        message=f"Adversarial mixed-script homoglyph detected in word '{word}'. Normalized to '{fixed_word}'.",
                        severity=DiagnosticSeverity.HIGH,
                        span=match.span(),
                        match_text=word,
                        suggestion=f"Use standard Latin spelling: {fixed_word}",
                    )
                )
                result = result[: match.start()] + fixed_word + result[match.end() :]

        return result, diags
