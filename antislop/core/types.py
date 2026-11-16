from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class DiagnosticSeverity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass
class Diagnostic:
    layer: str
    rule_id: str
    message: str
    severity: DiagnosticSeverity
    span: Tuple[int, int]
    match_text: str = ""
    suggestion: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "layer": self.layer,
            "rule_id": self.rule_id,
            "message": self.message,
            "severity": self.severity.value,
            "span": list(self.span),
            "match_text": self.match_text,
            "suggestion": self.suggestion,
            "metadata": self.metadata,
        }


@dataclass
class MetricResult:
    burstiness: float = 0.0          # Standard deviation of sentence lengths
    lexical_entropy: float = 0.0     # Shannon entropy of token distribution
    type_token_ratio: float = 0.0    # Unique words / total words
    slop_density: float = 0.0        # Violations per 100 words
    em_dash_rate: float = 0.0        # Em-dashes per 1,000 words
    flesch_reading_ease: float = 0.0 # 0-100: Higher is easier to read (US Plain Writing standard)
    flesch_kincaid_grade: float = 0.0# Grade level equivalent (e.g. 8.0 = 8th grade)
    total_words: int = 0
    total_sentences: int = 0
    content_density_pct: float = 0.0 # Construct validity: Content words / total words * 100
    reliability_score: float = 100.0 # Intra-document stylistic consistency (0-100)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "burstiness": round(self.burstiness, 2),
            "lexical_entropy": round(self.lexical_entropy, 3),
            "type_token_ratio": round(self.type_token_ratio, 3),
            "slop_density": round(self.slop_density, 3),
            "em_dash_rate": round(self.em_dash_rate, 2),
            "flesch_reading_ease": round(self.flesch_reading_ease, 1),
            "flesch_kincaid_grade": round(self.flesch_kincaid_grade, 1),
            "content_density_pct": round(self.content_density_pct, 1),
            "reliability_score": round(self.reliability_score, 1),
            "total_words": self.total_words,
            "total_sentences": self.total_sentences,
        }


@dataclass
class SlopReport:
    score: float                      # 0 (extreme slop) to 100 (clean, natural prose)
    status: str                       # PASSED | FLAGGED | REJECTED
    diagnostics: List[Diagnostic] = field(default_factory=list)
    metrics: MetricResult = field(default_factory=MetricResult)
    remediated_text: Optional[str] = None
    fix_log: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": round(self.score, 1),
            "status": self.status,
            "metrics": self.metrics.to_dict(),
            "diagnostic_count": len(self.diagnostics),
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "fix_log": self.fix_log,
            "remediated_text": self.remediated_text,
        }
