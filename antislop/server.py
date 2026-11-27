"""
server.py — AntiSlop Headless REST API Microservice
===================================================
Production-ready FastAPI service exposing deterministic AI-quality audits,
closed-loop paraphrasing, and OASIS SARIF v2.1.0 endpoints.

Run standalone:
    python -m antislop.server --port 8000
    antislop serve --port 8000
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from antislop import __version__
from antislop.core.config import AntislopConfig, PROFILE_PRESETS
from antislop.core.pipeline import AntislopPipeline
from antislop.adapters.sarif_exporter import export_to_sarif
from antislop.layers.paraphraser import ClosedLoopParaphraser

app = FastAPI(
    title="AntiSlop API",
    description="Deterministic AI Text Quality, Slop Diagnostics & Compliance Framework",
    version=__version__,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Enable CORS for browser extensions (Overleaf, Google Docs), local web apps & tools
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared pipeline instance
_pipeline = AntislopPipeline()


# ── Pydantic Request / Response Schemas ───────────────────────────────────────

class AnalyzeRequest(BaseModel):
    text: str = Field(..., description="Text or Markdown content to analyze", min_length=1)
    profile: Optional[str] = Field("balanced", description="Genre profile: balanced, academic, technical-docs, journalism, creative-essay, narrative-nonfiction, legal-brief")
    deep_fix: bool = Field(False, description="Whether to apply structural deterministic repairs (throat-clearing, participles)")
    output_format: str = Field("json", description="Output schema: 'json' or 'sarif'")


class RemediateRequest(BaseModel):
    text: str = Field(..., description="Text to sanitize and de-slop", min_length=1)
    deep_fix: bool = Field(True, description="Whether to strip throat-clearing openers and trailing participles")


class ParaphraseRequest(BaseModel):
    text: str = Field(..., description="Text to paraphrase and verify", min_length=1)
    engine: str = Field("deterministic", description="Engine: 'deterministic', 'ollama', or 'api'")
    model: Optional[str] = Field("llama3.2:latest", description="Model name for Ollama or API")
    length_strategy: Optional[str] = Field("balanced", description="Word budget strategy: 'balanced', 'condense', 'expand', 'readability_cadence'")
    api_key: Optional[str] = Field(None, description="API key for cloud gateway")
    base_url: Optional[str] = Field("https://api.openai.com/v1", description="OpenAI-compatible base URL")


class HealthResponse(BaseModel):
    status: str
    version: str
    active_rules: int
    profiles: List[str]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
def health_check():
    """Health check endpoint for Kubernetes liveness/readiness probes & browser extensions."""
    return HealthResponse(
        status="ok",
        version=__version__,
        active_rules=len(_pipeline.lexical_layer.rules),
        profiles=list(PROFILE_PRESETS.keys()),
    )


@app.get("/api/v1/feeds")
def get_feeds():
    """Returns catalog of verified multi-layer feeds across all diagnostic layers."""
    from antislop.core.updater import MultiLayerFeedEngine
    engine = MultiLayerFeedEngine()
    return {
        "count": len(engine.get_feed_catalog()),
        "feeds": engine.get_feed_catalog(),
        "last_updated": engine.get_last_updated(),
    }


@app.post("/api/v1/feeds/sync")
def sync_feeds(layer: Optional[str] = None):
    """Triggers verifiable synchronization for all layers or a specific target layer."""
    from antislop.core.updater import MultiLayerFeedEngine
    engine = MultiLayerFeedEngine()
    if layer:
        logs = engine.update_layer(layer)
        return {"layer": layer, "logs": logs}
    logs = engine.update_all()
    return {"results": logs}


@app.post("/api/v1/analyze")
def analyze_text(req: AnalyzeRequest) -> Dict[str, Any]:
    """
    Analyze text for AI slop, Wikipedia editorial tells, Unicode leaks, and cadence.
    Returns composite quality score (0-100), metric diagnostics, and optional SARIF.
    """
    config = AntislopConfig.from_dict({"profile": req.profile or "balanced"})
    pipeline = AntislopPipeline(config)

    report = pipeline.analyze(req.text, auto_sanitize=True, deep_fix=req.deep_fix)

    if req.output_format.lower() == "sarif":
        return export_to_sarif(report, file_uri="api_input.txt")

    return report.to_dict()


@app.post("/api/v1/remediate")
def remediate_text(req: RemediateRequest) -> Dict[str, Any]:
    """
    Sanitizes Unicode leaks, agent delimiters, and applies deterministic deep fixes.
    Returns clean remediated text with an audit log of fixes.
    """
    report = _pipeline.analyze(req.text, auto_sanitize=True, deep_fix=req.deep_fix)
    return {
        "original_length": len(req.text),
        "remediated_text": report.remediated_text,
        "diagnostics_resolved": len(report.diagnostics),
        "fix_log": report.fix_log or [],
        "composite_score": report.score,
    }


@app.post("/api/v1/paraphrase")
def paraphrase_text(req: ParaphraseRequest) -> Dict[str, Any]:
    """
    Closed-loop paraphrasing: rewrites text and verifies the rewrite through AntiSlop.
    Guarantees residual slop score improvement before returning.
    """
    paraphraser = ClosedLoopParaphraser(_pipeline)

    try:
        strategy = req.length_strategy or "balanced"
        if req.engine == "deterministic":
            res = paraphraser.reword_deterministic(req.text, length_strategy=strategy)
        elif req.engine == "ollama":
            res = paraphraser.paraphrase_ollama(req.text, model=req.model or "llama3.2:latest", length_strategy=strategy)
        elif req.engine == "groq":
            groq_key = req.api_key or os.environ.get("GROQ_API_KEY", "")
            if not groq_key:
                raise HTTPException(status_code=400, detail="Groq API key required (pass api_key or set GROQ_API_KEY)")
            res = paraphraser.paraphrase_groq(
                req.text,
                api_key=groq_key,
                model=req.model or "qwen/qwen3.8-27b",
                length_strategy=strategy,
            )
        elif req.engine == "api":
            if not req.api_key:
                raise HTTPException(status_code=400, detail="api_key required for cloud API gateway")
            res = paraphraser.paraphrase_openai_compatible(
                req.text,
                api_key=req.api_key,
                base_url=req.base_url or "https://api.openai.com/v1",
                model=req.model or "gpt-4o-mini",
                length_strategy=strategy,
            )
        else:
            raise HTTPException(status_code=400, detail=f"Unknown engine: {req.engine}")

        return {
            "original_score": res.original_report.score,
            "verified_score": res.verification_report.score,
            "score_delta": res.score_delta,
            "rewritten_text": res.rewritten_text,
            "latency_ms": res.latency_ms,
            "verification_status": res.verification_report.status,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Paraphrase failed: {e}")


@app.get("/api/v1/badge")
def get_badge(score: int = Query(100, ge=0, le=100)):
    """Shields.io-compatible endpoint for generating live documentation badges."""
    color = "brightgreen" if score >= 85 else ("yellow" if score >= 60 else "red")
    return {
        "schemaVersion": 1,
        "label": "AI Quality",
        "message": f"{score}/100",
        "color": color,
    }


@app.post("/api/v1/imrad")
def analyze_imrad(req: AnalyzeRequest) -> Dict[str, Any]:
    """Section-aware IMRaD manuscript calibration endpoint."""
    from antislop.layers.section_calibrator import calibrate_imrad_manuscript
    cfg = AntislopConfig.from_dict({"profile": req.profile or "academic"})
    pipe = AntislopPipeline(cfg)
    rep = calibrate_imrad_manuscript(req.text, pipeline=pipe)
    return rep.to_dict()


class BibtexRequest(BaseModel):
    bibtex: str = Field(..., min_length=5)
    check_online: bool = Field(True)


@app.post("/api/v1/bibtex")
def audit_bibtex_endpoint(req: BibtexRequest) -> Dict[str, Any]:
    """BibTeX hallucination & DOI verification endpoint."""
    from antislop.adapters.bibtex_auditor import audit_bibtex
    rep = audit_bibtex(req.bibtex, check_online=req.check_online)
    return rep.to_dict()


def start_server(host: str = "0.0.0.0", port: int = 8000):
    import uvicorn
    print(f"\n🚀 Starting AntiSlop REST API Server on http://{host}:{port} ...")
    print(f"📖 Interactive OpenAPI Docs: http://{host}:{port}/docs\n")
    uvicorn.run("antislop.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    start_server()
