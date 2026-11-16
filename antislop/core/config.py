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


PROFILE_PRESETS: Dict[str, Dict[str, Any]] = {
    "academic": {
        "stylometrics": {"min_burstiness": 4.0, "min_entropy": 0.60, "min_type_token_ratio": 0.35},
        "lexical": {"max_em_dashes_per_1000_words": 3.0},
        "wikipedia": {"check_vague_attributions": False},
    },
    "technical-docs": {
        "stylometrics": {"min_burstiness": 4.5, "min_entropy": 0.58, "min_type_token_ratio": 0.35},
        "lexical": {"max_em_dashes_per_1000_words": 2.5},
        "wikipedia": {"check_rule_of_three": False},
    },
    "journalism": {
        "stylometrics": {"min_burstiness": 8.0, "min_entropy": 0.70, "min_type_token_ratio": 0.45},
        "lexical": {"max_em_dashes_per_1000_words": 1.0},
        "wikipedia": {"check_trailing_participles": True, "check_false_dichotomies": True},
    },
    "balanced": {
        "stylometrics": {"min_burstiness": 6.0, "min_entropy": 0.65, "min_type_token_ratio": 0.40},
        "lexical": {"max_em_dashes_per_1000_words": 1.5},
        "wikipedia": {"check_trailing_participles": True, "check_false_dichotomies": True},
    },
    "creative-essay": {
        "stylometrics": {"min_burstiness": 9.0, "min_entropy": 0.72, "min_type_token_ratio": 0.45},
        "lexical": {"max_em_dashes_per_1000_words": 6.0},
        "wikipedia": {"check_trailing_participles": False, "check_cliche_sections": False},
    },
    "narrative-nonfiction": {
        "stylometrics": {"min_burstiness": 7.5, "min_entropy": 0.68, "min_type_token_ratio": 0.42},
        "lexical": {"max_em_dashes_per_1000_words": 4.0},
        "wikipedia": {"check_trailing_participles": False, "check_rule_of_three": True},
    },
    "legal-brief": {
        "stylometrics": {"min_burstiness": 3.0, "min_entropy": 0.52, "min_type_token_ratio": 0.32},
        "lexical": {"max_em_dashes_per_1000_words": 1.0},
        "wikipedia": {"check_vague_attributions": False, "check_false_dichotomies": False, "check_rule_of_three": False},
    },
}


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
        profile_name = data.get("profile", "balanced")
        preset = PROFILE_PRESETS.get(profile_name, PROFILE_PRESETS["balanced"])

        # Merge preset with custom configs
        cfg = cls(profile=profile_name)

        # Apply preset defaults
        if "stylometrics" in preset:
            cfg.stylometrics = StylometricsConfig(**preset["stylometrics"])
        if "lexical" in preset:
            cfg.lexical = LexicalConfig(**preset["lexical"])
        if "wikipedia" in preset:
            cfg.wikipedia = WikipediaConfig(**preset["wikipedia"])

        # Override with explicit user configs
        if "unicode" in data:
            cfg.unicode = UnicodeConfig(**data["unicode"])
        if "lexical" in data:
            for k, v in data["lexical"].items():
                setattr(cfg.lexical, k, v)
        if "wikipedia" in data:
            for k, v in data["wikipedia"].items():
                setattr(cfg.wikipedia, k, v)
        if "stylometrics" in data:
            for k, v in data["stylometrics"].items():
                setattr(cfg.stylometrics, k, v)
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
