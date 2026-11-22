"""
slop_miner.py — Dynamic AI Slop Mining Engine
==============================================
Uses fast LLM extraction (Groq / Ollama / OpenAI) to scan corpora, academic papers,
or user documents, automatically uncovering emerging AI clichés, structural crutches,
and formulaic hedges not yet present in static dictionaries.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from antislop.core.updater import PROTECTED_CORE_VOCABULARY
from antislop.core.pipeline import AntislopPipeline


@dataclass
class SlopCandidate:
    phrase: str
    pattern: str
    category: str  # "metaphor", "transition", "puffery", "sycophancy", "passive_rut"
    explanation: str
    suggestion: str
    severity: str  # "WARNING" or "INFO"
    occurrences: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


SYSTEM_PROMPT_SLOP_MINER = (
    "You are an expert computational lexicographer and forensic linguist specializing in detecting "
    "machine-generated AI text from LLMs (ChatGPT, Claude, Llama, Gemini, Qwen).\n\n"
    "Your objective is to inspect the user's text and identify RECURRING AI CLICHES, FORMULAIC HEDGES, "
    "DECORATIVE METAPHORS, OR EMPTY CORPORATE/ACADEMIC BUZZWORDS that are symptomatic of LLM output.\n\n"
    "DO NOT flag standard, necessary domain vocabulary (e.g., 'research', 'data', 'patients', 'study', 'results', 'methods', 'analysis', 'system').\n\n"
    "Look specifically for:\n"
    "1. Metaphorical flourishes ('rich tapestry', 'beacon of hope', 'interwoven fabric', 'testament to', 'mosaic of')\n"
    "2. Overused introductory transitions ('In the rapidly evolving landscape of', 'It is crucial to consider', 'delves deeply into')\n"
    "3. Empty praise/puffery ('groundbreaking', 'pivotal milestone', 'paramount importance', 'transformative paradigm')\n"
    "4. Symmetrical pseudo-profundity ('not merely X, but Y', 'serves as both a shield and a sword')\n"
    "5. Formulaic concluding summaries ('In conclusion, X reminds us that', 'As we look to the future')\n\n"
    "Return a strict JSON array of candidate items with this exact schema:\n"
    "[\n"
    "  {\n"
    "    \"phrase\": \"exact phrase as found in text\",\n"
    "    \"category\": \"metaphor | transition | puffery | sycophancy\",\n"
    "    \"explanation\": \"Brief rationale for why this is a machine-generated tell\",\n"
    "    \"suggestion\": \"Better human alternative or empty string to delete\",\n"
    "    \"severity\": \"WARNING | INFO\"\n"
    "  }\n"
    "]\n"
    "Return ONLY the raw JSON array. Do not include any greeting, conversational text, or markdown code blocks outside the JSON."
)


class DynamicSlopMiner:
    """
    Extracts, validates, and hot-loads newly discovered AI slop patterns
    into AntiSlop's runtime ruleset.
    """

    def __init__(self, pipeline: Optional[AntislopPipeline] = None, rulesets_dir: Optional[Path] = None):
        self.pipeline = pipeline or AntislopPipeline()
        self.rulesets_dir = rulesets_dir or (Path(__file__).resolve().parent.parent / "rulesets")
        self.custom_rules_file = self.rulesets_dir / "custom_mined_rules.json"

    def _get_existing_rules_patterns(self) -> Set[str]:
        """Collects all currently active patterns to prevent duplicate suggestions."""
        patterns = set()
        if hasattr(self.pipeline, "lexical_layer") and hasattr(self.pipeline.lexical_layer, "rules"):
            for rule in self.pipeline.lexical_layer.rules:
                if hasattr(rule, "pattern") and hasattr(rule.pattern, "pattern"):
                    patterns.add(rule.pattern.pattern.lower())
        return patterns

    def mine_text(
        self,
        text: str,
        api_key: Optional[str] = None,
        model: str = "qwen/qwen3.8-27b",
        timeout: float = 30.0,
    ) -> List[SlopCandidate]:
        """
        Sends text to Groq LLM extraction, sanitizes output, filters against protected
        core vocabulary, counts actual text occurrences, and returns verified candidates.
        """
        if not text or len(text.strip()) < 50:
            return []

        key = api_key or os.environ.get("GROQ_API_KEY", "")
        if not key:
            raise ValueError("Groq API key required for dynamic slop mining (pass api_key or set GROQ_API_KEY)")

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT_SLOP_MINER},
                {"role": "user", "content": f"Analyze this text for emerging AI slop phrases and cliches:\n\n{text[:6000]}"},
            ],
            "temperature": 0.3,
        }

        url = "https://api.groq.com/openai/v1/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
                "User-Agent": "AntiSlop/2.0 (Windows NT 10.0; Win64; x64)",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                raw_content = res_data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            raise RuntimeError(f"Slop mining API request failed: {e}")

        # Parse JSON from model response (handling potential markdown fences)
        cleaned_json = raw_content
        if "```json" in cleaned_json:
            cleaned_json = cleaned_json.split("```json", 1)[1].split("```", 1)[0].strip()
        elif "```" in cleaned_json:
            cleaned_json = cleaned_json.split("```", 1)[1].split("```", 1)[0].strip()

        try:
            items = json.loads(cleaned_json)
            if not isinstance(items, list):
                items = [items]
        except Exception:
            # Fallback regex extraction of JSON objects
            json_match = re.search(r"\[.*\]", cleaned_json, re.DOTALL)
            if json_match:
                try:
                    items = json.loads(json_match.group(0))
                except Exception:
                    return []
            else:
                return []

        existing_patterns = self._get_existing_rules_patterns()
        candidates: List[SlopCandidate] = []
        lower_text = text.lower()

        for item in items:
            if not isinstance(item, dict):
                continue
            phrase = str(item.get("phrase", "")).strip()
            if not phrase or len(phrase) < 4:
                continue

            clean_phrase = re.sub(r'["\']', '', phrase).strip()
            words = clean_phrase.lower().split()

            # Quench attempt to ban single core English vocabulary words
            if len(words) == 1 and words[0] in PROTECTED_CORE_VOCABULARY:
                continue

            # Construct word-boundary regex pattern
            safe_pattern = r"\b" + re.escape(clean_phrase) + r"\b"
            if safe_pattern.lower() in existing_patterns:
                continue

            # Verify pattern exists in text and count occurrences
            try:
                compiled = re.compile(safe_pattern, re.IGNORECASE)
                matches = list(compiled.finditer(text))
                count = len(matches)
            except re.error:
                continue

            if count == 0 and clean_phrase.lower() in lower_text:
                count = lower_text.count(clean_phrase.lower())

            candidates.append(
                SlopCandidate(
                    phrase=clean_phrase,
                    pattern=safe_pattern,
                    category=item.get("category", "cliche"),
                    explanation=item.get("explanation", "Detected as recurring AI formulaic phrase"),
                    suggestion=item.get("suggestion", ""),
                    severity=item.get("severity", "WARNING").upper() if item.get("severity", "WARNING").upper() in ("WARNING", "INFO") else "WARNING",
                    occurrences=max(1, count),
                )
            )

        return candidates

    def save_candidates(
        self,
        candidates: List[SlopCandidate],
        target_file: Optional[Path] = None,
    ) -> int:
        """
        Saves candidate rules into the custom mined ruleset file.
        Returns the total number of rules now persisted.
        """
        dest = target_file or self.custom_rules_file
        existing_data = {"version": "1.0", "name": "custom_mined_rules", "entries": []}

        if dest.exists():
            try:
                existing_data = json.loads(dest.read_text(encoding="utf-8"))
            except Exception:
                pass

        existing_entries = existing_data.get("entries", [])
        existing_patterns = {e.get("pattern", "").lower() for e in existing_entries}

        added = 0
        for cand in candidates:
            if cand.pattern.lower() not in existing_patterns:
                existing_entries.append({
                    "pattern": cand.pattern,
                    "suggestion": cand.suggestion,
                    "explanation": f"[Dynamic Slop Miner] {cand.explanation}",
                    "severity": cand.severity,
                    "category": cand.category,
                })
                existing_patterns.add(cand.pattern.lower())
                added += 1

        existing_data["entries"] = existing_entries
        dest.write_text(json.dumps(existing_data, indent=2, ensure_ascii=False), encoding="utf-8")

        # Hot-reload pipeline so newly saved rules are active immediately!
        if hasattr(self.pipeline, "reload_rulesets"):
            self.pipeline.reload_rulesets()
        elif hasattr(self.pipeline, "lexical_layer") and hasattr(self.pipeline.lexical_layer, "load_rules"):
            self.pipeline.lexical_layer.load_rules()

        return len(existing_entries)
