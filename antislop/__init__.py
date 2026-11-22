"""
Antislop: Unified Multimodal Anti-Slop Framework.
"""

import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from antislop.adapters.stream_interceptor import StreamInterceptor
from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import Diagnostic, DiagnosticSeverity, MetricResult, SlopReport
from antislop.core.updater import MultiLayerFeedEngine, RuleUpdater
from antislop.layers.deterministic_fixer import DeterministicFixer

__version__ = "1.1.0"
__all__ = [
    "AntislopConfig",
    "AntislopPipeline",
    "DeterministicFixer",
    "MultiLayerFeedEngine",
    "RuleUpdater",
    "StreamInterceptor",
    "Diagnostic",
    "DiagnosticSeverity",
    "MetricResult",
    "SlopReport",
]
