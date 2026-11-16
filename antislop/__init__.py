"""
Antislop: Unified Multimodal Anti-Slop Framework.
"""

from antislop.adapters.stream_interceptor import StreamInterceptor
from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import Diagnostic, DiagnosticSeverity, MetricResult, SlopReport
from antislop.core.updater import RuleUpdater
from antislop.layers.deterministic_fixer import DeterministicFixer

__version__ = "0.2.0"
__all__ = [
    "AntislopConfig",
    "AntislopPipeline",
    "DeterministicFixer",
    "RuleUpdater",
    "StreamInterceptor",
    "Diagnostic",
    "DiagnosticSeverity",
    "MetricResult",
    "SlopReport",
]
