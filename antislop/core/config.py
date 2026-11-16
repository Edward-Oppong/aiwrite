from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class UnicodeConfig:
    strip_zero_width: bool = True
    normalize_nfkc: bool = True
    replace_nbsp: bool = True
    filter_agent_tokens: bool = True
    fix_fullwidth_punct: bool = True
    preserve_emoji_zwj: bool = True
    preserve_arabic_indic_zwnj: bool = True


@dataclass
class LexicalConfig:
    enabled: bool = True
    banned_rulesets: List[str] = field(default_factory=lambda: ["gptslop_core"])
    max_em_dashes_per_1000_words: float = 1.5
    custom_banned_patterns: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class WikipediaConfig:
    enabled: bool = True
    check_trailing_participles: bool = True
    check_false_dichotomies: bool = True
    check_vague_attributions: bool = True
    check_cliche_sections: bool = True
    check_rule_of_three: bool = True


@dataclass
class StylometricsConfig:
    enabled: bool = True
    min_burstiness: float = 6.0
    min_entropy: float = 0.65
    min_type_token_ratio: float = 0.40


@dataclass
class AutoUpdateConfig:
    enabled: bool = True
    interval_hours: float = 24.0
    feeds: Dict[str, str] = field(default_factory=dict)


@dataclass
class AntislopConfig:
    profile: str = "balanced"
    unicode: UnicodeConfig = field(default_factory=UnicodeConfig)
    lexical: LexicalConfig = field(default_factory=LexicalConfig)
    wikipedia: WikipediaConfig = field(default_factory=WikipediaConfig)
    stylometrics: StylometricsConfig = field(default_factory=StylometricsConfig)
    auto_update: AutoUpdateConfig = field(default_factory=AutoUpdateConfig)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AntislopConfig:
        cfg = cls()
        if "profile" in data:
            cfg.profile = data["profile"]
        if "unicode" in data:
            cfg.unicode = UnicodeConfig(**data["unicode"])
        if "lexical" in data:
            cfg.lexical = LexicalConfig(**data["lexical"])
        if "wikipedia" in data:
            cfg.wikipedia = WikipediaConfig(**data["wikipedia"])
        if "stylometrics" in data:
            cfg.stylometrics = StylometricsConfig(**data["stylometrics"])
        if "auto_update" in data:
            cfg.auto_update = AutoUpdateConfig(**data["auto_update"])
        return cfg

    @classmethod
    def load_file(cls, path: str | Path) -> AntislopConfig:
        p = Path(path)
        if not p.exists():
            return cls()
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)
