"""
stream_interceptor.py — Real-time Streaming Output Filter
==========================================================
Python generator middleware that intercepts AI streaming output token-by-token
and filters leaked agent delimiters, Unicode artifacts, and critical slop patterns
*before* they reach the caller.

Usage (wrapping an OpenAI-style streaming response):
    from antislop.adapters.stream_interceptor import StreamInterceptor

    interceptor = StreamInterceptor()
    for clean_chunk in interceptor.wrap(openai_stream_generator()):
        print(clean_chunk, end="", flush=True)

Usage (wrapping any string iterable):
    for chunk in interceptor.wrap(iter(["Hello,", " delve", " into", " the concept"])):
        print(chunk, end="")
    # → "Hello,  examine the concept"

The interceptor operates on a rolling buffer so multi-token patterns spanning
chunk boundaries are still caught correctly.
"""

from __future__ import annotations

import re
from typing import Generator, Iterable, List, Tuple

from antislop.layers.unicode_sanitizer import UnicodeSanitizer
from antislop.core.config import AntislopConfig


# ---------------------------------------------------------------------------
# Critical patterns to intercept immediately (do not buffer past these)
# ---------------------------------------------------------------------------
_CRITICAL_DELIMITER_PATTERNS: List[Tuple[str, str]] = [
    # OpenAI / Anthropic / generic system delimiters
    (r"<\|im_start\|>", ""),
    (r"<\|im_end\|>", ""),
    (r"<\|endoftext\|>", ""),
    (r"\[INST\]", ""),
    (r"\[/INST\]", ""),
    (r"<<SYS>>", ""),
    (r"<</SYS>>", ""),
    (r"<s>", ""),
    (r"</s>", ""),
    (r"\[SYSTEM\]", ""),
    (r"\[USER\]", ""),
    (r"\[ASSISTANT\]", ""),
    # DeepSeek thinking tags (should not leak into output)
    (r"<think>.*?</think>", ""),
    (r"<think>", ""),
    (r"</think>", ""),
    # Anthropic Claude artifacts
    (r"Human:", ""),
    (r"Assistant:", ""),
]

# High-frequency single-token slop substitutions (applied only when replace=True)
_QUICK_SUBSTITUTIONS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdelve\b", re.IGNORECASE), "examine"),
    (re.compile(r"\bdelves\b", re.IGNORECASE), "examines"),
    (re.compile(r"\bdelved\b", re.IGNORECASE), "examined"),
    (re.compile(r"\bdelving\b", re.IGNORECASE), "examining"),
    (re.compile(r"\bunveiling\b", re.IGNORECASE), "revealing"),
    (re.compile(r"\bunveil\b", re.IGNORECASE), "reveal"),
    (re.compile(r"\btapestry\b", re.IGNORECASE), "fabric"),
    (re.compile(r"\bfostering\b", re.IGNORECASE), "building"),
    (re.compile(r"\bfoster\b", re.IGNORECASE), "build"),
    (re.compile(r"\bleverage\b", re.IGNORECASE), "use"),
    (re.compile(r"\bleverages\b", re.IGNORECASE), "uses"),
    (re.compile(r"\bharnessing\b", re.IGNORECASE), "using"),
    (re.compile(r"\bsynergies\b", re.IGNORECASE), "advantages"),
    (re.compile(r"\bsynergy\b", re.IGNORECASE), "cooperation"),
]

# Compiled critical patterns (eagerly applied)
_COMPILED_CRITICAL: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(pat, re.DOTALL | re.IGNORECASE), repl)
    for pat, repl in _CRITICAL_DELIMITER_PATTERNS
]


class StreamInterceptor:
    """
    Generator middleware for real-time AI stream sanitization.

    Parameters
    ----------
    replace_slop : bool
        When True, applies deterministic single-token substitutions (delve→examine etc.)
        while streaming. Keeps text natural without buffering the entire response.
    buffer_size : int
        Rolling buffer size in characters. Needs to be large enough to catch multi-token
        patterns that span chunk boundaries (default 512 chars is sufficient for all
        known delimiter patterns).
    config : AntislopConfig | None
        Optional config to customize unicode sanitizer settings.
    """

    def __init__(
        self,
        replace_slop: bool = True,
        buffer_size: int = 512,
        config: AntislopConfig | None = None,
    ):
        self.replace_slop = replace_slop
        self.buffer_size = buffer_size
        self._unicode = UnicodeSanitizer((config or AntislopConfig()).unicode)
        self._buffer = ""
        self._total_filtered = 0
        self._substitutions_made: List[str] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def wrap(self, stream: Iterable[str]) -> Generator[str, None, None]:
        """
        Wrap any string iterable (chunks from an LLM streaming API) and
        yield sanitized chunks. Flushes the remaining buffer when the stream ends.
        """
        self._buffer = ""
        self._total_filtered = 0
        self._substitutions_made = []

        for chunk in stream:
            if not chunk:
                continue

            self._buffer += chunk

            # Flush everything except the last `buffer_size` chars,
            # which we keep to catch patterns spanning the next chunk
            if len(self._buffer) > self.buffer_size:
                safe_len = len(self._buffer) - self.buffer_size
                to_emit = self._buffer[:safe_len]
                self._buffer = self._buffer[safe_len:]
                cleaned = self._clean(to_emit)
                if cleaned:
                    yield cleaned

        # Stream ended — flush remaining buffer
        if self._buffer:
            cleaned = self._clean(self._buffer)
            self._buffer = ""
            if cleaned:
                yield cleaned

    def wrap_openai(self, stream: Iterable) -> Generator[str, None, None]:
        """
        Convenience wrapper for OpenAI-style streaming response objects.
        Extracts .choices[0].delta.content from each chunk automatically.
        """
        def _extract(chunk) -> str:
            try:
                content = chunk.choices[0].delta.content
                return content if content is not None else ""
            except (AttributeError, IndexError, TypeError):
                return ""

        return self.wrap((_extract(c) for c in stream))

    def wrap_anthropic(self, stream: Iterable) -> Generator[str, None, None]:
        """
        Convenience wrapper for Anthropic-style streaming events.
        Handles content_block_delta events automatically.
        """
        def _extract(event) -> str:
            try:
                if event.type == "content_block_delta":
                    return event.delta.text or ""
            except AttributeError:
                pass
            return ""

        return self.wrap((_extract(e) for e in stream))

    @property
    def stats(self) -> dict:
        """Return sanitization statistics for the last wrapped stream."""
        return {
            "chars_filtered": self._total_filtered,
            "substitutions": self._substitutions_made,
        }

    # ------------------------------------------------------------------
    # Internal cleaning pipeline
    # ------------------------------------------------------------------

    def _clean(self, text: str) -> str:
        # Step 1: Strip critical delimiter patterns unconditionally
        cleaned = text
        for pattern, replacement in _COMPILED_CRITICAL:
            before = len(cleaned)
            cleaned = pattern.sub(replacement, cleaned)
            self._total_filtered += before - len(cleaned)

        # Step 2: Unicode Layer 0 sanitization (ZWS, BOM, full-width)
        cleaned, _ = self._unicode.sanitize(cleaned)

        # Step 3: Optional quick-substitution pass
        if self.replace_slop:
            for pattern, replacement in _QUICK_SUBSTITUTIONS:
                new = pattern.sub(replacement, cleaned)
                if new != cleaned:
                    self._substitutions_made.append(
                        f"'{pattern.pattern}' → '{replacement}'"
                    )
                    cleaned = new

        return cleaned
