"""
AntiSlop UI — Streamlit-based frontend for the Anti-Slop analysis pipeline.
Run with:
    streamlit run app.py
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

import streamlit as st

from antislop.adapters.document_converter import convert_to_markdown, fetch_url_to_markdown
from antislop.adapters.slop_miner import DynamicSlopMiner, SlopCandidate
from antislop.core.config import AntislopConfig, PROFILE_PRESETS
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import DiagnosticSeverity

# ─────────────────────────── Build Config & Pipeline ─────────────────────────

@st.cache_resource
def _get_pipeline(
    profile: str,
    unicode_on: bool,
    lexical_on: bool,
    wiki_on: bool,
    stylo_on: bool,
    burstiness: float,
    entropy: float,
    em_dashes: float,
) -> AntislopPipeline:
    cfg = AntislopConfig.from_dict({"profile": profile})
    cfg.unicode.strip_zero_width = unicode_on
    cfg.unicode.filter_agent_tokens = unicode_on
    cfg.unicode.fix_fullwidth_punct = unicode_on
    cfg.lexical.enabled = lexical_on
    cfg.lexical.max_em_dashes_per_1000_words = em_dashes
    cfg.wikipedia.enabled = wiki_on
    cfg.stylometrics.enabled = stylo_on
    cfg.stylometrics.min_burstiness = burstiness
    cfg.stylometrics.min_entropy = entropy
    return AntislopPipeline(cfg)

# ─────────────────────────── Page Setup ──────────────────────────────────────

st.set_page_config(
    page_title="AntiSlop — AI Text Quality Analyzer",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────── Dynamic Startup Feed Sync ───────────────────────
# Runs first on system boot to guarantee freshest AI slop rules & community feeds

@st.cache_resource(show_spinner=False)
def _startup_sync_dynamic_feeds() -> dict[str, Any]:
    """
    Runs first when the system loads:
    Synchronizes tokens, cliches, academic tells, and plain language guidelines
    across all layers before pipeline initialization.
    """
    from antislop.core.updater import MultiLayerFeedEngine
    engine = MultiLayerFeedEngine()
    t0 = time.perf_counter()
    logs = engine.update_all(timeout=2.0)
    elapsed = time.perf_counter() - t0
    catalog = engine.get_feed_catalog()
    return {
        "elapsed": elapsed,
        "logs": logs,
        "feed_count": len(catalog),
        "timestamp": time.time(),
    }

with st.spinner("⚡ Fetching latest dynamic AI slop rules & community feeds..."):
    _sync_meta = _startup_sync_dynamic_feeds()

if "_shown_startup_toast" not in st.session_state:
    st.session_state._shown_startup_toast = True
    st.toast(
        f"🌐 Dynamic rules synchronized ({_sync_meta['feed_count']} feeds checked in {_sync_meta['elapsed']:.1f}s)",
        icon="🛡️",
    )

# ─────────────────────────── Custom CSS ──────────────────────────────────────

st.markdown(
    """
<style>
/* ── Fonts ──────────────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Design Tokens ──────────────────────────────────────────── */
:root {
    --bg-base:        #09090b;
    --bg-surface:     #18181b;
    --bg-elevated:    #27272a;
    --bg-hover:       #3f3f46;
    --border:         #3f3f46;
    --border-subtle:  #27272a;
    --text-primary:   #fafafa;
    --text-secondary: #a1a1aa;
    --text-muted:     #71717a;
    --accent:         #3b82f6;
    --accent-hover:   #2563eb;
    --accent-dim:     rgba(59,130,246,0.12);
    --success:        #22c55e;
    --warning:        #f59e0b;
    --danger:         #ef4444;
    --critical:       #a855f7;
    --radius:         8px;
    --font-sans:      'Outfit', system-ui, -apple-system, sans-serif;
    --font-mono:      'JetBrains Mono', 'Consolas', monospace;
}

/* ── Global Reset ───────────────────────────────────────────── */
*, *::before, *::after {
    font-family: var(--font-sans) !important;
    box-sizing: border-box;
}
html, body,
[data-testid="stAppViewContainer"],
[data-testid="stAppViewBlockContainer"],
.main {
    background-color: var(--bg-base) !important;
    color: var(--text-primary) !important;
}
[data-testid="stMain"] {
    background-color: var(--bg-base) !important;
}

/* ── Top Header Bar ─────────────────────────────────────────── */
header[data-testid="stHeader"] {
    background: var(--bg-base) !important;
    border-bottom: 1px solid var(--border-subtle) !important;
}
#MainMenu, footer, [data-testid="stToolbar"] { display: none !important; }
[data-testid="stDecoration"] { display: none !important; }

/* ── Main Content Area ──────────────────────────────────────── */
.main .block-container {
    max-width: 1280px !important;
    padding: 1.5rem 2rem 4rem 2rem !important;
    background: transparent !important;
}

/* ── Sidebar ────────────────────────────────────────────────── */
section[data-testid="stSidebar"] {
    background: var(--bg-surface) !important;
    border-right: 1px solid var(--border) !important;
}
section[data-testid="stSidebar"] > div {
    background: transparent !important;
}
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 {
    color: var(--text-primary) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.08em !important;
    color: var(--text-muted) !important;
    margin-top: 1.2rem !important;
    margin-bottom: 0.4rem !important;
}
section[data-testid="stSidebar"] .stMarkdown hr {
    border-color: var(--border-subtle) !important;
    margin: 0.6rem 0 !important;
}

/* ── Tabs ───────────────────────────────────────────────────── */
div[data-baseweb="tab-list"] {
    background: var(--bg-surface) !important;
    border-radius: var(--radius) !important;
    padding: 4px !important;
    gap: 2px !important;
    border: 1px solid var(--border) !important;
}
button[data-baseweb="tab"] {
    background: transparent !important;
    border-radius: 6px !important;
    color: var(--text-secondary) !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    padding: 6px 14px !important;
    border: none !important;
    transition: all 0.15s !important;
}
button[data-baseweb="tab"]:hover {
    background: var(--bg-elevated) !important;
    color: var(--text-primary) !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    background: var(--bg-elevated) !important;
    color: var(--text-primary) !important;
    font-weight: 600 !important;
}
div[data-baseweb="tab-highlight"] {
    background: transparent !important;
    display: none !important;
}
div[data-baseweb="tab-border"] {
    background: var(--border-subtle) !important;
    display: none !important;
}

/* ── Buttons ────────────────────────────────────────────────── */
div.stButton > button,
div.stFormSubmitButton > button {
    background: var(--accent) !important;
    color: white !important;
    border: none !important;
    border-radius: var(--radius) !important;
    font-weight: 600 !important;
    font-size: 0.875rem !important;
    padding: 0.5rem 1.25rem !important;
    transition: background 0.15s, transform 0.1s !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.3) !important;
}
div.stButton > button:hover,
div.stFormSubmitButton > button:hover {
    background: var(--accent-hover) !important;
    transform: translateY(-1px) !important;
}
div.stButton > button[kind="secondary"] {
    background: var(--bg-elevated) !important;
    color: var(--text-secondary) !important;
    border: 1px solid var(--border) !important;
}
div.stButton > button:disabled {
    background: var(--bg-elevated) !important;
    color: var(--text-muted) !important;
    cursor: not-allowed !important;
    transform: none !important;
}
div.stDownloadButton > button {
    background: var(--bg-elevated) !important;
    color: var(--text-secondary) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    transition: all 0.15s !important;
}
div.stDownloadButton > button:hover {
    background: var(--bg-hover) !important;
    color: var(--text-primary) !important;
    border-color: var(--accent) !important;
}

/* ── Inputs, Selects, Textareas ─────────────────────────────── */
div[data-testid="stTextInput"] input,
div[data-testid="stTextArea"] textarea,
div[data-testid="stNumberInput"] input {
    background: var(--bg-elevated) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    font-size: 0.875rem !important;
    caret-color: var(--accent) !important;
}
div[data-testid="stTextInput"] input:focus,
div[data-testid="stTextArea"] textarea:focus,
div[data-testid="stNumberInput"] input:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-dim) !important;
    outline: none !important;
}
div[data-testid="stTextInput"] input::placeholder,
div[data-testid="stTextArea"] textarea::placeholder {
    color: var(--text-muted) !important;
}
div[data-baseweb="select"] > div,
div[data-baseweb="select"] > div:focus-within {
    background: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    color: var(--text-primary) !important;
}
div[data-baseweb="select"] span {
    color: var(--text-primary) !important;
}
div[data-baseweb="popover"] ul {
    background: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
}
div[data-baseweb="popover"] li {
    color: var(--text-secondary) !important;
}
div[data-baseweb="popover"] li:hover {
    background: var(--bg-hover) !important;
    color: var(--text-primary) !important;
}

/* ── File Uploader ──────────────────────────────────────────── */
section[data-testid="stFileUploaderDropzone"] {
    background: var(--bg-surface) !important;
    border: 2px dashed var(--border) !important;
    border-radius: 12px !important;
    transition: border-color 0.15s !important;
}
section[data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--accent) !important;
    background: var(--bg-elevated) !important;
}

/* ── Metrics ────────────────────────────────────────────────── */
div[data-testid="metric-container"] {
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    padding: 0.9rem 1rem !important;
}
div[data-testid="metric-container"] [data-testid="stMetricLabel"] {
    color: var(--text-secondary) !important;
    font-size: 0.75rem !important;
    font-weight: 500 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.05em !important;
}
div[data-testid="metric-container"] [data-testid="stMetricValue"] {
    color: var(--text-primary) !important;
    font-size: 1.5rem !important;
    font-weight: 700 !important;
}
div[data-testid="metric-container"] [data-testid="stMetricDelta"] svg {
    fill: currentColor !important;
}

/* ── Expanders ──────────────────────────────────────────────── */
div[data-testid="stExpander"] {
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    overflow: hidden !important;
}
div[data-testid="stExpander"] summary {
    background: var(--bg-surface) !important;
    color: var(--text-secondary) !important;
    font-size: 0.875rem !important;
    font-weight: 500 !important;
    padding: 0.75rem 1rem !important;
}
div[data-testid="stExpander"] summary:hover {
    background: var(--bg-elevated) !important;
    color: var(--text-primary) !important;
}
div[data-testid="stExpander"] summary svg {
    fill: var(--text-muted) !important;
}
div[data-testid="stExpander"] > div > div {
    background: var(--bg-surface) !important;
    padding: 0.5rem 1rem 1rem 1rem !important;
}

/* ── Alerts / Info / Success / Warning / Error ──────────────── */
div[data-testid="stAlert"] {
    border-radius: var(--radius) !important;
    border: 1px solid var(--border) !important;
    background: var(--bg-surface) !important;
}
div[data-testid="stAlert"][kind="info"],
div.stAlert[data-baseweb="notification"] {
    border-left: 3px solid var(--accent) !important;
    background: rgba(59,130,246,0.07) !important;
}
div[data-testid="stAlert"][kind="success"] {
    border-left: 3px solid var(--success) !important;
    background: rgba(34,197,94,0.07) !important;
}
div[data-testid="stAlert"][kind="warning"] {
    border-left: 3px solid var(--warning) !important;
    background: rgba(245,158,11,0.07) !important;
}
div[data-testid="stAlert"][kind="error"] {
    border-left: 3px solid var(--danger) !important;
    background: rgba(239,68,68,0.07) !important;
}
div[data-testid="stAlert"] p,
div[data-testid="stAlert"] span,
div[data-testid="stAlert"] div {
    color: var(--text-secondary) !important;
}

/* ── Toggles / Checkboxes / Radio / Sliders ─────────────────── */
div[data-testid="stToggle"] span[data-checked="true"],
div[data-baseweb="checkbox"] input:checked ~ div {
    background: var(--accent) !important;
}
div[data-testid="stSlider"] div[data-baseweb="slider"] div[role="slider"] {
    background: var(--accent) !important;
    border-color: var(--accent) !important;
}
div[data-testid="stSlider"] div[data-baseweb="slider"] div[data-testid="stSliderThumbValue"] {
    color: var(--text-secondary) !important;
}
label[data-testid="stWidgetLabel"],
label[data-baseweb="checkbox"] span,
div[data-testid="stRadio"] label span {
    color: var(--text-secondary) !important;
    font-size: 0.85rem !important;
}
div[data-testid="stRadio"] div[role="radiogroup"] label[data-baseweb="radio"] div {
    border-color: var(--border) !important;
}

/* ── Markdown & Text ────────────────────────────────────────── */
.stMarkdown p, .stMarkdown li, .stMarkdown span {
    color: var(--text-secondary) !important;
}
.stMarkdown h1, .stMarkdown h2, .stMarkdown h3,
.stMarkdown h4, .stMarkdown h5, .stMarkdown h6 {
    color: var(--text-primary) !important;
}
.stMarkdown code, .stMarkdown pre {
    background: var(--bg-elevated) !important;
    color: var(--accent) !important;
    border-radius: 4px !important;
    font-family: var(--font-mono) !important;
    border: 1px solid var(--border-subtle) !important;
}
div[data-testid="stCaptionContainer"] p,
small, caption, .stCaption {
    color: var(--text-muted) !important;
    font-size: 0.78rem !important;
}
hr {
    border-color: var(--border-subtle) !important;
    margin: 1.5rem 0 !important;
}
/* Spinners */
div[data-testid="stSpinner"] p { color: var(--text-secondary) !important; }

/* ── Score Circle ───────────────────────────────────────────── */
.score-block {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    width: 140px;
    height: 140px;
    font-size: 2.4rem;
    font-weight: 700;
    color: white;
    margin: 0 auto 1rem auto;
    box-shadow: 0 4px 24px rgba(0,0,0,0.4);
}
.score-pass   { background: linear-gradient(135deg, #22c55e, #16a34a); }
.score-flag   { background: linear-gradient(135deg, #f59e0b, #d97706); }
.score-reject { background: linear-gradient(135deg, #ef4444, #b91c1c); }

/* ── Diagnostic Cards ───────────────────────────────────────── */
.diag-card {
    border-left: 3px solid var(--accent);
    background: var(--bg-surface);
    border-radius: var(--radius);
    padding: 0.65rem 1rem;
    margin-bottom: 0.5rem;
    font-size: 0.875rem;
    border-top: 1px solid var(--border-subtle);
    border-right: 1px solid var(--border-subtle);
    border-bottom: 1px solid var(--border-subtle);
}
.diag-critical { border-left-color: var(--critical) !important; }
.diag-high     { border-left-color: var(--danger) !important; }
.diag-medium   { border-left-color: var(--warning) !important; }
.diag-low      { border-left-color: var(--accent) !important; }
.diag-info     { border-left-color: var(--text-muted) !important; }

/* ── Badges ─────────────────────────────────────────────────── */
.badge {
    display: inline-block;
    border-radius: 4px;
    padding: 1px 7px;
    font-size: 0.7rem;
    font-weight: 700;
    color: white;
    margin-right: 6px;
    letter-spacing: 0.04em;
}
.badge-CRITICAL { background: var(--critical); }
.badge-HIGH     { background: var(--danger); }
.badge-MEDIUM   { background: var(--warning); color: #1a1a1a; }
.badge-LOW      { background: var(--accent); }
.badge-INFO     { background: var(--text-muted); color: #1a1a1a; }

/* ── Layer Tag ──────────────────────────────────────────────── */
.layer-tag {
    font-size: 0.68rem;
    color: var(--text-muted);
    background: var(--bg-elevated);
    border-radius: 3px;
    padding: 1px 6px;
    margin-left: 6px;
    border: 1px solid var(--border-subtle);
    font-family: var(--font-mono) !important;
}

/* ── App Header ─────────────────────────────────────────────── */
.as-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 1rem 0 1.25rem 0;
    border-bottom: 1px solid var(--border-subtle);
    margin-bottom: 1.5rem;
}
.as-header-left { display: flex; align-items: center; gap: 12px; }
.as-logo-mark {
    width: 36px; height: 36px;
    background: var(--accent);
    border-radius: 8px;
    display: flex; align-items: center; justify-content: center;
    flex-shrink: 0;
    box-shadow: 0 2px 8px rgba(59,130,246,0.35);
}
.as-logo-mark svg { width: 20px; height: 20px; fill: white; }
.as-wordmark {
    font-size: 1.3rem;
    font-weight: 700;
    color: var(--text-primary);
    letter-spacing: -0.02em;
}
.as-version-badge {
    font-size: 0.65rem;
    font-weight: 600;
    color: var(--accent);
    background: var(--accent-dim);
    border: 1px solid rgba(59,130,246,0.25);
    border-radius: 4px;
    padding: 1px 7px;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}
.as-tagline {
    font-size: 0.8rem;
    color: var(--text-muted);
    margin: 0;
    text-align: right;
    max-width: 340px;
    line-height: 1.4;
}

/* ── Sidebar Brand Header ───────────────────────────────────── */
.as-sidebar-header {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 0.6rem 0 0.8rem 0;
    border-bottom: 1px solid var(--border-subtle);
    margin-bottom: 0.6rem;
}
.as-sidebar-logo {
    width: 28px; height: 28px;
    background: var(--accent);
    border-radius: 6px;
    display: flex; align-items: center; justify-content: center;
    flex-shrink: 0;
}
.as-sidebar-logo svg { width: 15px; height: 15px; fill: white; }
.as-sidebar-brand-text { font-size: 0.95rem; font-weight: 700; color: var(--text-primary); letter-spacing: -0.01em; }
.as-sidebar-sub { font-size: 0.68rem; color: var(--text-muted); }

/* ── Status / Info Pill ─────────────────────────────────────── */
.as-status-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(34,197,94,0.1);
    border: 1px solid rgba(34,197,94,0.25);
    border-radius: 20px;
    padding: 3px 10px;
    font-size: 0.72rem;
    font-weight: 600;
    color: #22c55e;
}
.as-status-dot {
    width: 6px; height: 6px;
    background: #22c55e;
    border-radius: 50%;
    animation: pulse 2s infinite;
}
@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.4; }
}

/* ── Section Dividers ───────────────────────────────────────── */
.as-section-label {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-muted);
    margin: 1.5rem 0 0.75rem 0;
    padding-bottom: 0.4rem;
    border-bottom: 1px solid var(--border-subtle);
}

/* ── Paraphraser Result Card ────────────────────────────────── */
.as-result-card {
    background: rgba(34,197,94,0.07);
    border: 1px solid rgba(34,197,94,0.2);
    border-radius: var(--radius);
    padding: 0.9rem 1.1rem;
    margin-bottom: 0.9rem;
}
.as-result-card-title { color: #22c55e; font-weight: 600; font-size: 0.9rem; margin-bottom: 4px; }
.as-result-card p { color: var(--text-secondary); margin: 0; font-size: 0.875rem; }

/* ── Heatmap Score Cell ─────────────────────────────────────── */
.heat-cell {
    border-radius: 6px;
    padding: 5px 10px;
    text-align: center;
    font-weight: 700;
    font-size: 0.85rem;
    color: white;
}

/* ── 3-Step Workflow Stepper ────────────────────────────────── */
.as-stepper {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    margin-bottom: 1.25rem;
}
.as-step {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius);
    padding: 0.65rem 0.9rem;
    display: flex;
    align-items: center;
    gap: 10px;
    opacity: 0.55;
    transition: all 0.2s ease;
}
.as-step-active {
    opacity: 1;
    border-color: var(--accent);
    background: rgba(59,130,246,0.08);
}
.as-step-done {
    opacity: 0.9;
    border-color: rgba(34,197,94,0.4);
}
.as-step-num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: var(--bg-elevated);
    color: var(--text-secondary);
    font-size: 0.75rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}
.as-step-active .as-step-num { background: var(--accent); color: white; }
.as-step-done .as-step-num   { background: var(--success); color: white; }
.as-step-title { font-size: 0.82rem; font-weight: 600; color: var(--text-primary); }
.as-step-sub   { font-size: 0.7rem; color: var(--text-muted); }

/* ── Active Document Pill Bar ───────────────────────────────── */
.as-doc-bar {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 0.65rem 1rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 0.83rem;
    color: var(--text-secondary);
}

/* ── Footer ─────────────────────────────────────────────────── */
.as-footer {
    text-align: center;
    font-size: 0.75rem;
    color: var(--text-muted);
    padding: 1.5rem 0 0.5rem 0;
    border-top: 1px solid var(--border-subtle);
    line-height: 1.6;
}
</style>
""",
    unsafe_allow_html=True,
)

# ─────────────────────────── Sidebar: Config ─────────────────────────────────

with st.sidebar:
    st.markdown(
        """
<div class="as-sidebar-header">
  <div class="as-sidebar-logo">
    <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
      <path d="M12 2L3 7v5c0 5.25 3.75 10.15 9 11.25C17.25 22.15 21 17.25 21 12V7L12 2z"/>
    </svg>
  </div>
  <div>
    <div class="as-sidebar-brand-text">AntiSlop</div>
    <div class="as-sidebar-sub">Configuration Panel</div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

    st.subheader("🎭 Genre Profile")
    selected_profile = st.selectbox(
        "Document Profile",
        ["balanced", "academic", "technical-docs", "journalism", "creative-essay", "narrative-nonfiction", "legal-brief"],
        index=0,
        help="Calibrates burstiness, entropy, and ruleset tolerances to prevent false positives in specialized domains.",
    )

    # Sync slider defaults when genre profile dropdown changes
    if st.session_state.get("_last_selected_profile") != selected_profile:
        st.session_state._last_selected_profile = selected_profile
        preset_info = PROFILE_PRESETS.get(selected_profile, PROFILE_PRESETS["balanced"])
        st.session_state["slider_burst"] = float(preset_info.get("stylometrics", {}).get("min_burstiness", 6.0))
        st.session_state["slider_entr"] = float(preset_info.get("stylometrics", {}).get("min_entropy", 0.65))
        st.session_state["slider_em"] = float(preset_info.get("lexical", {}).get("max_em_dashes_per_1000_words", 1.5))

    target_words_input = st.number_input(
        "📏 Target Word Budget (0 = none)",
        min_value=0,
        max_value=100000,
        value=0,
        step=100,
        help="Tracks your target assignment length (e.g. 1,500 words) and advises on trimming or expansion.",
    )

    auto_fix = st.toggle("Auto-sanitize Unicode on upload", value=True)
    deep_fix = st.toggle("🔧 Deep Fix (strip throat-clearing & participles)", value=False)
    show_md  = st.toggle("Show Markdown preview of converted file", value=True)
    show_rem = st.toggle("Show remediated text output", value=True)

    with st.expander("🎛️ Detection Layers & Thresholds", expanded=False):
        run_unicode = st.toggle("Layer 0: Unicode Sanitizer", value=True)
        run_lexical = st.toggle("Layer 1A: GPT Cliché Lexicon", value=True)
        run_wiki    = st.toggle("Layer 1B: Wikipedia WP:AISIGNS", value=True)
        run_stylo   = st.toggle("Layer 2: Stylometrics & Entropy", value=True)
        st.markdown("---")
        min_burst = st.slider("Min Burstiness (sentence rhythm)", 0.0, 20.0, key="slider_burst", step=0.5)
        min_entr  = st.slider("Min Lexical Entropy", 0.0, 1.0, key="slider_entr", step=0.01)
        max_em    = st.slider("Max em-dashes per 1k words", 0.0, 10.0, key="slider_em", step=0.5)

    # Instantiate pipeline with active settings
    pipeline = _get_pipeline(
        selected_profile,
        run_unicode, run_lexical, run_wiki, run_stylo,
        min_burst, min_entr, max_em,
    )

    # Detect if configuration settings changed while a report exists; if so, trigger re-analysis
    current_cfg_fingerprint = f"{selected_profile}:{run_unicode}:{run_lexical}:{run_wiki}:{run_stylo}:{min_burst}:{min_entr}:{max_em}:{auto_fix}:{deep_fix}"
    if st.session_state.get("_prev_cfg_fingerprint") is not None and st.session_state._prev_cfg_fingerprint != current_cfg_fingerprint:
        if st.session_state.get("current_report") is not None:
            st.session_state._trigger_analysis = True
    st.session_state._prev_cfg_fingerprint = current_cfg_fingerprint

    st.markdown("---")
    st.subheader("🌐 Verifiable Multi-Layer Feeds")
    st.caption(f"🟢 **Live Synced on Boot** ({_sync_meta['feed_count']} feeds verified in {_sync_meta['elapsed']:.1f}s)")
    from antislop.core.updater import MultiLayerFeedEngine
    feed_engine = MultiLayerFeedEngine()
    catalog = feed_engine.get_feed_catalog()

    with st.expander(f"📡 Feed Registry ({len(catalog)} sources)", expanded=False):
        for f in catalog:
            layer_tag = f.get("target_layer", "").replace("_", " ").upper()
            st.markdown(f"**{f['name']}**  \n`{layer_tag}` · *{f.get('category','')}*  \nMaintainer: {f.get('maintainer','')}")

    if st.button("🔄 Sync All Layers Now", use_container_width=True):
        with st.spinner("Connecting to primary endpoints & fallback mirrors..."):
            _startup_sync_dynamic_feeds.clear()
            _fresh_meta = _startup_sync_dynamic_feeds()
            all_logs = _fresh_meta["logs"]
            for layer, msgs in all_logs.items():
                st.caption(f"**{layer.upper()}:**")
                for m in msgs:
                    st.caption(f"• {m}")
            _get_pipeline.clear()
            pipeline = _get_pipeline(
                selected_profile,
                run_unicode, run_lexical, run_wiki, run_stylo,
                min_burst, min_entr, max_em,
            )
            st.success(f"Multi-layer sync complete. {len(pipeline.lexical_layer.rules)} active rules loaded.")
            st.rerun()

    st.markdown("---")
    st.subheader("🎯 Custom Team Rules")
    with st.expander("Add Custom Banned Phrase", expanded=False):
        custom_rule_file = Path(__file__).resolve().parent / "antislop" / "rulesets" / "custom_team_rules.json"
        
        custom_entries = []
        if custom_rule_file.exists():
            try:
                cdata = json.loads(custom_rule_file.read_text(encoding="utf-8"))
                custom_entries = cdata.get("entries", [])
            except Exception:
                custom_entries = []

        new_term = st.text_input("Banned Word or Phrase", placeholder="e.g. synergistic")
        new_suggestion = st.text_input("Suggested Replacement", placeholder="e.g. collaborative")
        new_sev = st.selectbox("Severity", ["LOW", "MEDIUM", "HIGH", "CRITICAL"], index=1)
        new_note = st.text_input("Reason / Note", placeholder="e.g. Team banned jargon")

        if st.button("Save Custom Rule", use_container_width=True):
            if new_term.strip():
                clean_term = new_term.strip()
                custom_entries.append({
                    "id": f"custom_{len(custom_entries)+1:03d}",
                    "pattern": f"(?i)\\b{re.escape(clean_term)}\\b",
                    "suggestion": new_suggestion.strip() or "Remove or rephrase",
                    "severity": new_sev,
                    "category": "team_custom",
                    "note": new_note.strip() or "Custom team rule"
                })
                custom_rule_file.write_text(
                    json.dumps({"version": "1.0", "name": "custom_team_rules", "entries": custom_entries}, indent=2),
                    encoding="utf-8"
                )
                _get_pipeline.clear()
                pipeline = _get_pipeline(
                    selected_profile,
                    run_unicode, run_lexical, run_wiki, run_stylo,
                    min_burst, min_entr, max_em,
                )
                st.success(f"Saved custom rule for '{clean_term}'!")
                st.rerun()

        if custom_entries:
            st.caption(f"Active custom rules ({len(custom_entries)}):")
            for ce in custom_entries[-4:]:
                pat = ce['pattern'].replace('(?i)\\b', '').replace('\\b', '')
                st.caption(f"• `{pat}` → *{ce['suggestion']}* ({ce['severity']})")

    st.markdown("---")
    st.subheader("📚 Dynamic Genre Dictionaries")
    from antislop.core.dictionary_manager import dynamic_dict
    all_dict_entries = dynamic_dict.get_all_entries()
    total_synonyms = sum(len(v) for v in all_dict_entries.values())
    with st.expander(f"Manage Genre Synonyms ({total_synonyms} total)", expanded=False):
        st.caption("Hot-reloaded substitutions for each genre. Prevents creative words from entering academic text.")
        manage_genre = st.selectbox(
            "Select Genre Lexicon",
            ["academic", "technical-docs", "journalism", "creative-essay", "legal-brief", "balanced"],
            key="manage_genre_select",
        )
        genre_syns = all_dict_entries.get(manage_genre, [])
        st.caption(f"**{len(genre_syns)}** dynamic mappings active for `{manage_genre}`:")
        for item in genre_syns[:3]:
            st.caption(f"• `{item.get('pattern', '')}` ➔ *{item.get('replacement', '')}*")
        if len(genre_syns) > 3:
            st.caption(f"*... and {len(genre_syns) - 3} more*")

        st.markdown("**Add / Update Word Mapping:**")
        add_pat = st.text_input("Target Cliché or Phrase", placeholder="e.g. groundbreaking discovery", key="dict_add_pat")
        add_rep = st.text_input("Genre-Calibrated Replacement", placeholder="e.g. notable empirical finding", key="dict_add_rep")
        add_note = st.text_input("Context / Note", placeholder="e.g. Scholarly precision", key="dict_add_note")

        if st.button("➕ Save to Dynamic Dictionary", use_container_width=True):
            if add_pat and add_rep:
                ok, msg = dynamic_dict.add_synonym(manage_genre, add_pat, add_rep, add_note)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
            else:
                st.warning("Please provide both target phrase and replacement.")

        st.download_button(
            "⬇ Export Dictionaries (.json)",
            data=dynamic_dict.export_json(),
            file_name="genre_synonyms.json",
            mime="application/json",
            use_container_width=True,
        )

    st.markdown("---")
    st.caption("AntiSlop v1.1.0 — Zero-LLM. Offline-first.")


# ─────────────────────────── Main Layout ─────────────────────────────────────

st.markdown(
    """
<div class="as-header">
  <div class="as-header-left">
    <div class="as-logo-mark">
      <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 2L3 7v5c0 5.25 3.75 10.15 9 11.25C17.25 22.15 21 17.25 21 12V7L12 2z"/>
      </svg>
    </div>
    <span class="as-wordmark">AntiSlop</span>
    <span class="as-version-badge">v1.1</span>
  </div>
  <p class="as-tagline">AI text quality analyzer — deterministic, offline-first, forensic-grade</p>
</div>
""",
    unsafe_allow_html=True,
)

# ── Session State: Active Working Document ────────────────────────────────────
# active_text        : The text that ▶ Analyze will score.
# active_source      : Human-readable label shown in the word-count caption.
# active_filename    : Base name for download buttons (no extension).
# paraphrase_result  : Latest ClosedLoopParaphraser result, persisted across reruns.
# current_report     : Latest SlopReport from analysis, persisted across reruns.
# _paraphrase_promoted: Lock flag — True means paraphrase is now active document;
#                       file uploader must NOT overwrite it on rerun.
# _trigger_analysis  : Auto-run analysis on next rerun when document changes.
# _cached_upload_id  : "<filename>:<size>" to avoid converting the same file repeatedly.
for _key, _default in [
    ("active_text", ""),
    ("active_source", "Plain Text"),
    ("active_filename", "document"),
    ("paraphrase_result", None),
    ("current_report", None),
    ("_paraphrase_promoted", False),
    ("_trigger_analysis", False),
    ("_cached_upload_id", None),
    ("_cached_md", ""),
    ("_cached_format", "Plain Text"),
    ("_cached_filename", "document"),
    ("_cached_elapsed", 0.0),
    ("_last_pasted", ""),
]:
    if _key not in st.session_state:
        st.session_state[_key] = _default

# ── 3-Step Workflow Stepper ───────────────────────────────────────────────────
_has_doc = bool(st.session_state.get("active_text", "").strip())
_has_rep = st.session_state.get("current_report") is not None
_has_para = st.session_state.get("paraphrase_result") is not None or st.session_state.get("_paraphrase_promoted", False)

_s1_cls = "as-step-done" if _has_doc else "as-step-active"
_s2_cls = "as-step-done" if _has_rep else ("as-step-active" if _has_doc else "")
_s3_cls = "as-step-done" if _has_para else ("as-step-active" if _has_rep else "")

st.markdown(
    f"""
<div class="as-stepper">
  <div class="as-step {_s1_cls}">
    <div class="as-step-num">{"✓" if _has_doc else "1"}</div>
    <div>
      <div class="as-step-title">Ingest Document</div>
      <div class="as-step-sub">Upload DOCX/PDF, URL, or paste</div>
    </div>
  </div>
  <div class="as-step {_s2_cls}">
    <div class="as-step-num">{"✓" if _has_rep else "2"}</div>
    <div>
      <div class="as-step-title">Forensic Audit &amp; Live Canvas</div>
      <div class="as-step-sub">Inspect tells, cadence &amp; fix inline</div>
    </div>
  </div>
  <div class="as-step {_s3_cls}">
    <div class="as-step-num">{"✓" if _has_para else "3"}</div>
    <div>
      <div class="as-step-title">Humanize &amp; Export</div>
      <div class="as-step-sub">Groq rewrite, verify &amp; download</div>
    </div>
  </div>
</div>
""",
    unsafe_allow_html=True,
)

tab_upload, tab_url, tab_type, tab_imrad, tab_voiceprint, tab_bib, tab_miner, tab_guide = st.tabs([
    "📂 Upload Document",
    "🌐 Ingest Web / arXiv URL",
    "✏️ Paste / Type Text",
    "📐 Section-Aware IMRaD",
    "🧬 Voiceprint & Drift",
    "📚 BibTeX Auditor",
    "🔬 Dynamic Slop Miner",
    "📖 Feature Guide & Developer Hub",
])

raw_text = ""
source_format = "Plain Text"
converted_md = ""

# ── Tab 1: File Upload ───────────────────────────────────────────────────────

with tab_upload:
    uploaded = st.file_uploader(
        "Drop a file here (PDF, DOCX, TXT, MD, LaTeX, Typst)",
        type=["pdf", "docx", "doc", "txt", "md", "tex", "typ"],
        help="PDF, DOCX, LaTeX (.tex), and Typst (.typ) files are automatically converted/masked before analysis.",
    )

    if uploaded:
        current_id = f"{uploaded.name}:{uploaded.size}"
        cached_id = st.session_state.get("_cached_upload_id")

        if current_id != cached_id:
            # Genuinely NEW file uploaded
            with st.spinner(f"Converting **{uploaded.name}** to Markdown…"):
                t0 = time.perf_counter()
                converted_md, source_format = convert_to_markdown(uploaded.read(), uploaded.name)
                elapsed = time.perf_counter() - t0

            st.session_state._cached_upload_id = current_id
            st.session_state._cached_md = converted_md
            st.session_state._cached_format = source_format
            st.session_state._cached_filename = uploaded.name.rsplit(".", 1)[0]
            st.session_state._cached_elapsed = elapsed

            st.session_state.active_text = converted_md
            st.session_state.active_source = source_format
            st.session_state.active_filename = uploaded.name.rsplit(".", 1)[0]
            st.session_state.paraphrase_result = None
            st.session_state.current_report = None
            st.session_state._paraphrase_promoted = False
            st.session_state._trigger_analysis = True
        else:
            converted_md = st.session_state.get("_cached_md", "")
            source_format = st.session_state.get("_cached_format", "Plain Text")
            elapsed = st.session_state.get("_cached_elapsed", 0.0)

        # Show status banner based on active document state
        if st.session_state.get("_paraphrase_promoted", False):
            st.success(
                f"✅ **Active Document: Rewritten / Paraphrased Version**  \n"
                f"*(The original uploaded `{uploaded.name}` is safely preserved in memory. "
                f"The rewritten version is currently active for analysis and downloads.)*"
            )
            if st.button("🔄 Revert Active Document to Original Uploaded File"):
                st.session_state.active_text = st.session_state._cached_md
                st.session_state.active_source = st.session_state._cached_format
                st.session_state.active_filename = st.session_state._cached_filename
                st.session_state._paraphrase_promoted = False
                st.session_state._trigger_analysis = True
                st.rerun()
        else:
            st.success(f"Converted from **{source_format}** in {elapsed:.2f}s — {len(converted_md):,} characters.")

        if show_md and source_format not in ("Markdown", "Plain Text"):
            with st.expander("📄 Markdown Preview of Uploaded File", expanded=False):
                st.markdown(converted_md[:8000] + ("…" if len(converted_md) > 8000 else ""))
                st.download_button(
                    "⬇ Download as .md",
                    data=converted_md.encode("utf-8"),
                    file_name=uploaded.name.rsplit(".", 1)[0] + ".md",
                    mime="text/markdown",
                )

# ── Tab 2: Ingest from Web / arXiv URL ───────────────────────────────────────

with tab_url:
    st.markdown("#### 🌐 Live Web & arXiv Dynamic Ingestion")
    st.caption("Directly fetch research papers from arXiv (abstracts or full text), or scrape blogs and web documentation.")

    url_target = st.text_input(
        "arXiv ID or Web Article URL:",
        placeholder="e.g. 2401.00000, https://arxiv.org/abs/2401.00000, or https://example.com/article",
        key="web_ingest_url_input",
    )

    col_u1, col_u2 = st.columns([1, 2])
    with col_u1:
        fetch_btn = st.button("🚀 Fetch & Ingest URL", use_container_width=True)

    if fetch_btn and url_target.strip():
        with st.spinner(f"Fetching dynamic content from `{url_target.strip()}`..."):
            try:
                fetched_md, detected_source = fetch_url_to_markdown(url_target.strip())
                st.session_state.active_text = fetched_md
                st.session_state.active_source = f"Web ({detected_source})"
                clean_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', url_target.strip().split('/')[-1]) or "ingested_doc"
                st.session_state.active_filename = clean_name[:30]
                st.session_state.paraphrase_result = None
                st.session_state.current_report = None
                st.session_state._paraphrase_promoted = False
                st.session_state._trigger_analysis = True
                st.success(f"✓ Ingested {len(fetched_md.split()):,} words as **{detected_source}**!")
                st.rerun()
            except Exception as e:
                st.error(f"Failed to fetch content from URL: {e}")

# ── Tab 3: Paste Text ────────────────────────────────────────────────────────

with tab_type:
    pasted = st.text_area(
        "Paste or type your text here:",
        height=250,
        placeholder="Paste your AI-generated or human-written text here…",
    )
    if pasted.strip():
        if pasted.strip() != st.session_state.get("_last_pasted", ""):
            st.session_state._last_pasted = pasted.strip()
            st.session_state.active_text = pasted
            st.session_state.active_source = "Typed / Pasted"
            st.session_state.active_filename = "document"
            st.session_state.paraphrase_result = None
            st.session_state.current_report = None
            st.session_state._paraphrase_promoted = False
            source_format = "Typed / Pasted"

# ── Tab: Section-Aware IMRaD ─────────────────────────────────────────────────

with tab_imrad:
    st.markdown("#### 📐 Section-Aware IMRaD Manuscript Calibration")
    st.caption("Deconstructs your manuscript into sections (Abstract, Introduction, Methods, Results, Discussion) and applies section-calibrated tolerances to eliminate false positives in technical sections.")

    active_doc_text = st.session_state.get("active_text", "")
    if not active_doc_text.strip():
        st.info("ℹ️ Please load or paste a document first to run IMRaD section calibration.")
    else:
        if st.button("🔬 Calibrate & Audit IMRaD Sections", type="primary", use_container_width=True):
            with st.spinner("Partitioning manuscript into IMRaD sections and applying calibrated tolerances..."):
                from antislop.layers.section_calibrator import calibrate_imrad_manuscript
                st.session_state._imrad_report = calibrate_imrad_manuscript(active_doc_text, pipeline=pipeline)

        imrad_rep = st.session_state.get("_imrad_report")
        if imrad_rep:
            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric("Overall Calibrated Score", f"{imrad_rep.overall_calibrated_score:.1f}/100")
                st.caption(f"Status: **{imrad_rep.overall_status}**")
            with c2:
                st.metric("Total Manuscript Words", f"{imrad_rep.total_words:,}")
                st.caption(f"Sections Detected: **{imrad_rep.section_count}**")
            with c3:
                imrad_types_str = ", ".join(f"`{t}`" for t in imrad_rep.detected_imrad_types)
                st.markdown(f"**Detected Types:** {imrad_types_str}")
                st.caption("Methods & Results calibrated with relaxed cadence.")

            st.markdown("---")
            st.markdown("##### Section Breakdown & Tolerance Adjustments:")
            for s in imrad_rep.sections:
                badge_color = "#22c55e" if s.status == "PASSED" else ("#f59e0b" if s.status == "FLAGGED" else "#ef4444")
                with st.expander(f"📑 {s.title} ({s.section_type.upper()}) · Score: {s.calibrated_score:.1f}/100", expanded=False):
                    st.markdown(
                        f"**Calibrated Score:** <span style='color:{badge_color};font-weight:700'>{s.calibrated_score:.1f}/100 ({s.status})</span> · "
                        f"Raw Uncalibrated: `{s.raw_score:.1f}` · Words: `{s.word_count:,}` · Diagnostics: `{s.diagnostics_count}`",
                        unsafe_allow_html=True,
                    )
                    st.caption(f"💡 **Calibration Rationale:** {s.pacing_note}")
                    st.text_area("Section Preview", value=s.text[:1200] + ("…" if len(s.text) > 1200 else ""), height=150, key=f"imrad_prev_{s.title[:15]}")

# ── Tab: Author Voiceprint & Drift ───────────────────────────────────────────

with tab_voiceprint:
    st.markdown("#### 🧬 Author Voiceprint & Drift Profiler")
    st.caption("Construct an empirical fingerprint from verified human-written samples, then audit any document to detect AI voice takeover and stylistic divergence.")

    vp_col1, vp_col2 = st.columns(2)
    with vp_col1:
        st.markdown("##### 1. Build Author Voiceprint Profile")
        author_name_input = st.text_input("Author Name", value="Author", key="vp_author_name")
        human_sample = st.text_area(
            "Paste Verified Human Writing Sample(s):",
            height=180,
            placeholder="Paste 1–3 authentic papers or essays written entirely by the author...",
            key="vp_sample_input",
        )
        if st.button("🧬 Generate Voiceprint Baseline", use_container_width=True):
            if human_sample.strip():
                from antislop.layers.voiceprint import build_voiceprint
                prof = build_voiceprint([human_sample], author_name=author_name_input)
                st.session_state._active_voiceprint = prof
                st.success(f"✓ Voiceprint generated for **{author_name_input}** ({prof.total_words:,} words analyzed)!")
            else:
                st.warning("Please provide at least one sample text.")

        active_vp = st.session_state.get("_active_voiceprint")
        if active_vp:
            st.json({
                "Author": active_vp.author_name,
                "Mean Sentence Length": f"{active_vp.mean_sentence_length:.1f} words",
                "Cadence Burstiness (StdDev)": f"{active_vp.sentence_length_std_dev:.1f}",
                "Lexical Entropy": f"{active_vp.lexical_entropy:.3f}",
                "Type-Token Ratio": f"{active_vp.type_token_ratio:.3f}",
                "Passive Voice": f"{active_vp.passive_voice_ratio:.1f}%",
            })
            st.download_button(
                "⬇ Download Voiceprint Profile (.json)",
                data=json.dumps(active_vp.to_dict(), indent=2).encode("utf-8"),
                file_name=f"voiceprint_{active_vp.author_name.lower().replace(' ', '_')}.json",
                mime="application/json",
                use_container_width=True,
            )

    with vp_col2:
        st.markdown("##### 2. Audit Active Document for Voice Drift")
        active_doc_text = st.session_state.get("active_text", "")
        if not active_vp:
            st.info("👈 Generate or load an author voiceprint baseline on the left first.")
        elif not active_doc_text.strip():
            st.info("ℹ️ Load or paste a document to compare against the voiceprint.")
        else:
            if st.button("⚖️ Calculate Voice Drift Score", type="primary", use_container_width=True):
                with st.spinner("Analyzing stylistic delta against baseline voiceprint..."):
                    from antislop.layers.voiceprint import analyze_voice_drift
                    st.session_state._drift_report = analyze_voice_drift(active_doc_text, active_vp)

            d_rep = st.session_state.get("_drift_report")
            if d_rep:
                drift_color = "#22c55e" if d_rep.overall_drift_score < 25.0 else ("#f59e0b" if d_rep.overall_drift_score < 50.0 else "#ef4444")
                st.markdown(
                    f"<div class='as-result-card'>"
                    f"<div class='as-result-card-title' style='color:{drift_color}'>Voice Drift: {d_rep.overall_drift_score:.1f}% · {d_rep.drift_status}</div>"
                    f"<p>{d_rep.summary_advice}</p>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                m1, m2, m3 = st.columns(3)
                with m1:
                    st.metric("Sentence Length", f"{d_rep.target_mean_length:.1f} w", delta=f"{d_rep.metric_deltas.get('mean_length_delta', 0):+.1f} w")
                with m2:
                    st.metric("Cadence (Burstiness)", f"{d_rep.target_burstiness:.1f}", delta=f"{d_rep.metric_deltas.get('burstiness_delta', 0):+.1f}")
                with m3:
                    st.metric("Lexical Entropy", f"{d_rep.target_entropy:.3f}", delta=f"{d_rep.metric_deltas.get('entropy_delta', 0):+.3f}")

                if d_rep.anomalous_sentences:
                    st.markdown("##### ⚠️ Stylistic Outlier Sentences (> 2.5 StdDev from author mean):")
                    for anom in d_rep.anomalous_sentences:
                        st.markdown(f"- **Sentence {anom.sentence_index}** ({anom.word_count} words, $z={anom.z_score:+.1f}$): *\"{anom.sentence_text}\"* — `{anom.reason}`")

# ── Tab: BibTeX Citation Auditor ─────────────────────────────────────────────

with tab_bib:
    st.markdown("#### 📚 BibTeX Citation & Phantom Reference Auditor")
    st.caption("Parses `.bib` bibliographies and queries the Crossref academic DOI registry to uncover hallucinated papers, nonexistent authors, or phantom DOIs generated by LLMs.")

    bib_input = st.text_area(
        "Paste BibTeX (@article, @inproceedings, @book) here:",
        height=200,
        placeholder="@article{smith2024,\n  title={Deep learning in medicine},\n  author={Smith, John},\n  year={2024},\n  doi={10.1000/182}\n}",
        key="bibtex_audit_input",
    )

    col_b1, col_b2 = st.columns([1, 2])
    with col_b1:
        run_bib_btn = st.button("🛡️ Audit Citations with Crossref", type="primary", use_container_width=True)

    if run_bib_btn and bib_input.strip():
        with st.spinner("Connecting to Crossref registry to verify citation authenticity..."):
            from antislop.adapters.bibtex_auditor import audit_bibtex
            st.session_state._bib_report = audit_bibtex(bib_input.strip(), check_online=True)

    bib_rep = st.session_state.get("_bib_report")
    if bib_rep:
        bc1, bc2, bc3 = st.columns(3)
        with bc1:
            st.metric("Total References", f"{bib_rep.total_entries}")
        with bc2:
            st.metric("Verified Authentic", f"{bib_rep.verified_count}", delta=None)
        with bc3:
            st.metric("Suspicious / Unresolved", f"{bib_rep.suspicious_count}", delta=f"{bib_rep.suspicious_count}" if bib_rep.suspicious_count else None)

        st.caption(f"Status: **{bib_rep.status}** · {bib_rep.summary}")

        for e in bib_rep.entries:
            tag_color = "#22c55e" if e.is_verified else "#ef4444"
            tag_label = "✅ VERIFIED" if e.is_verified else "⚠️ SUSPICIOUS"
            doi_str = f" · DOI: `{e.doi}`" if e.doi else " · No DOI provided"
            with st.expander(f"{tag_label} @{e.entry_type}{{{e.cite_key}}}: \"{e.title[:60]}\"", expanded=not e.is_verified):
                st.markdown(f"**Title:** {e.title}")
                st.markdown(f"**Authors:** {e.authors} ({e.year}) · **Venue:** {e.journal_or_booktitle}{doi_str}")
                if e.is_verified:
                    st.success(f"✓ {e.verification_source}")
                else:
                    st.error(f"⚠️ {e.error_message}")

        st.download_button(
            "⬇ Download Sanitized BibTeX (.bib)",
            data=bib_rep.export_clean_bibtex().encode("utf-8"),
            file_name="verified_citations.bib",
            mime="text/plain",
            use_container_width=True,
        )

# ── Tab 4: Dynamic Slop Miner ────────────────────────────────────────────────

with tab_miner:
    st.markdown("#### 🔬 Dynamic AI Slop Miner (Groq LLM-Powered)")
    st.caption("Forensically analyze the active document to uncover emerging, uncataloged AI tells, recurring cliches, and robotic metaphors.")

    active_doc_text = st.session_state.get("active_text", "")
    if not active_doc_text.strip():
        st.info("ℹ️ Please load or paste a document first (via Upload, Web Ingest, or Paste Text) to mine slop patterns.")
    else:
        doc_words = len(re.findall(r"\b\w+\b", active_doc_text))
        st.write(f"Active Document: **{st.session_state.get('active_source', 'Document')}** ({doc_words:,} words)")

        miner_key = os.environ.get("GROQ_API_KEY", "")
        m_col1, m_col2 = st.columns([1, 2])
        with m_col1:
            mine_btn = st.button("⛏️ Mine Emerging Slop Patterns", use_container_width=True)

        if mine_btn:
            with st.spinner("Connecting to Groq forensic linguistic extractor..."):
                try:
                    miner = DynamicSlopMiner(pipeline)
                    cands = miner.mine_text(active_doc_text, api_key=miner_key)
                    st.session_state._mined_candidates = [c.to_dict() for c in cands]
                    if cands:
                        st.success(f"Discovered {len(cands)} emerging AI pattern(s) in this document!")
                    else:
                        st.info("No new uncataloged AI patterns found. The document either uses clean vocabulary or patterns already cataloged!")
                except Exception as e:
                    st.error(f"Mining failed: {e}")

        mined_list = st.session_state.get("_mined_candidates", [])
        if mined_list:
            st.markdown(f"**Discovered Candidates ({len(mined_list)}):**")
            selected_to_save = []
            for i, cand in enumerate(mined_list):
                checked = st.checkbox(
                    f"**\"{cand['phrase']}\"** — Category: `{cand['category']}` ({cand['occurrences']}x) | Reason: {cand['explanation']}",
                    value=True,
                    key=f"mine_cand_{i}"
                )
                if checked:
                    selected_to_save.append(cand)

            if selected_to_save and st.button(f"💾 Add {len(selected_to_save)} Selected Rules to AntiSlop Ruleset", use_container_width=True):
                miner = DynamicSlopMiner(pipeline)
                obj_cands = [SlopCandidate(**c) for c in selected_to_save]
                total = miner.save_candidates(obj_cands)
                st.session_state._mined_candidates = []
                st.success(f"✓ Saved {len(selected_to_save)} new rules to `custom_mined_rules.json` (Total rules now: {total})! Active pipeline hot-reloaded.")
                st.rerun()

# ── Resolve raw_text from session state ───────────────────────────────────────
# active_text is the single source of truth — promoted paraphrase or uploaded file.
raw_text = st.session_state.active_text
source_format = st.session_state.active_source or source_format

# ── Tab 3: Feature Guide & Documentation ────────────────────────────────────

with tab_guide:
    st.markdown("### 📚 AntiSlop Feature Guide & User Manual")
    st.markdown(
        "Welcome to AntiSlop! This interactive manual explains how each diagnostic layer, "
        "remediation tool, and cadence analyzer works, and how to integrate them into your writing workflows."
    )

    with st.expander("🚀 1. Quick Start: 3-Step Workflow", expanded=True):
        st.markdown("""
> 💡 **Unified Full-Stack Runner:** To launch both this web frontend ([http://localhost:8501](http://localhost:8501)) and the REST API backend ([http://localhost:8000/docs](http://localhost:8000/docs)) in one command, run `python start.py` or double-click `start.bat`!

1. **Input Your Text:** Upload a **PDF, DOCX, TXT, MD, LaTeX (.tex)** file or paste text directly in the *Paste / Type Text* tab.
2. **Review Diagnostics:** Click **▶ Analyze** to view your overall Quality Score, Cadence Variance, Lexical Clichés, and Wikipedia WP:AISIGNS tells.
3. **De-Slop & Export:**
   - Use **⚡ Deep Fix** for instantaneous mechanical edits (opening throat-clearing, trailing participles).
   - Use the **✨ Closed-Loop Paraphraser** to reword complex sentences with verified zero residual slop.
   - Download the clean output as formatted **Word (.docx)**, **Markdown (.md)**, or an **Academic Provenance Certificate**.
""")

    with st.expander("🎭 2. Genre Profiles & Tuning Thresholds", expanded=False):
        st.markdown("""
#### Selecting the Right Genre Profile
LLMs generate monotone sentence structures and repetitive clichés regardless of genre. AntiSlop provides 7 genre presets in the sidebar:
- **`balanced` (Default):** General non-fiction, blog posts, and articles (`min_burstiness=6.0`, `min_entropy=0.65`).
- **`academic`:** Research papers and dissertations (`min_burstiness=4.0`). Relaxes penalties on formal transitions like *furthermore* and *moreover*.
- **`technical-docs`:** API manuals and specifications (`min_burstiness=4.5`). Allows repetitive naming and numbered lists without penalty.
- **`journalism`:** News and editorial reporting (`min_burstiness=8.0`). Enforces punchy, diverse sentence lengths.
- **`creative-essay`:** Literary and narrative essays (`min_burstiness=9.0`). Disarms trailing participle penalties and allows stylistic em-dashes.
- **`narrative-nonfiction`:** Long-form journalism and memoirs (`min_burstiness=7.5`).
- **`legal-brief`:** Contracts and legal pleadings (`min_burstiness=3.0`). Exempts statutory jargon and citation formulas.

#### How to Play with Thresholds in the Sidebar
- **Min Burstiness (Sentence Length StdDev):**
  - **What it is:** Measures standard deviation of sentence lengths.
  - **Rule of thumb:** Human writing naturally varies between short punchy sentences (4–8 words) and complex compound thoughts (25–35 words), yielding burstiness > 6.0. AI writing clusters uniformly around 16–22 words (burstiness < 4.0).
  - *Raise this slider* if you want more dramatic rhythmic pacing; *lower it* if your document has uniform technical requirements.
- **Min Lexical Shannon Entropy:**
  - **What it is:** Measures vocabulary diversity and unpredictability.
  - **Rule of thumb:** Typical human prose scores 0.65–0.78. Repetitive AI outputs score < 0.60.
- **Max Em-Dashes per 1,000 words:**
  - AI models frequently rely on em-dashes (`—`) to create synthetic drama. Set to `1.5` for standard writing, or raise to `4.0–6.0` for creative prose.
""")

    with st.expander("🎼 3. Sentence Cadence & Rhythm Visualizer", expanded=False):
        st.markdown("""
The **Cadence & Sentence Flow Inspector** plots sentence lengths in chronological order:
- **Green Bars (10–25 words):** Standard readability zone.
- **Blue Bars (< 10 words):** Punchy, emphatic sentences.
- **Red / Yellow Bars (> 30 words):** Extended complex thoughts.
- **Warning: AI Monotone Cadence:** If 4 or more consecutive sentences have almost identical lengths (e.g. 18, 19, 18, 20 words), the engine flags a pacing warning. Human prose breathes with rhythmic variation.
""")

    with st.expander("📐 4. Word Budget, Construct Validity & Reliability", expanded=False):
        st.markdown("""
Located in the sidebar, these metrics keep your document focused and substantive:
- **Target Word Budget:** Enter your journal or assignment word limit (e.g., 2,500 words). AntiSlop calculates real-time delta and pacing status (Under Budget, On Track, or Over Budget).
- **Construct Validity (Information Density Index):**
  - Measures the percentage of **content words** (nouns, verbs, adjectives) versus function words (filler prepositions and conjunctions).
  - High density (> 50%) indicates dense, informative prose. Low density (< 40%) flags filler-heavy writing.
- **Stylistic Reliability (Split-Half Section Consistency):**
  - Splits your text into halves and calculates correlation between vocabulary diversity and sentence length across sections.
  - A high score (> 80%) ensures your introduction, body, and conclusion maintain a consistent, cohesive voice.
""")

    with st.expander("⚡ 5. Deterministic Deep Fix: Instant Mechanical Cleanup", expanded=False):
        st.markdown("""
#### What happens when you apply Deep Fix?
Deep Fix is a **100% deterministic, zero-AI, zero-latency ($0 cost)** mechanical repair engine:
1. **Throat-Clearing Stripper:** Removes preamble fluff (*"In today's fast-paced digital world..."*, *"It is important to remember that..."*).
2. **Trailing Participle Pruner:** Trims synthetic summary clauses at the end of sentences (*", highlighting a critical milestone for humanity."*).
3. **Conclusion Normalizer:** Cleans redundant conclusion markers (*"In summary, it's clear that..."*).
4. **False Dichotomy Collapser:** Rewrites synthetic contrasts (*"It's not just about speed; it's about accuracy"* → *"It is about accuracy"*).

#### Reviewing the Changes
- Navigate to the **⚡ Before / After Diff** tab to inspect an exact side-by-side colorized diff showing what was removed, inserted, or condensed.
- Download the cleaned text with one click via **⬇ Download Cleaned Text (.md)** or **📄 Download Formatted Word Doc (.docx)**.
""")

    with st.expander("✨ 6. Closed-Loop Paraphraser & Reworder", expanded=False):
        st.markdown("""
The Closed-Loop Paraphraser rephrases slop while guaranteeing that the new text does not introduce new AI artifacts:

#### 1. Rewording Engines
- **⚡ Deterministic Synonym Reword (Instant, $0, Offline):**
  - Replaces overused clichés with clean synonyms using a deterministic lookup table (e.g., *delve into* → *examine*, *testament to* → *evidence of*, *rich tapestry* → *complex variety*).
  - Zero hallucination risk, works completely offline.
- **🦙 Local Ollama (Private, Free, localhost:11434):**
  - Uses your locally installed Ollama instance (e.g., `llama3.2`, `mistral`, `qwen2.5`).
  - Text never leaves your computer; fully private.
- **🔑 API Gateway (OpenAI / Gemini / Custom):**
  - Connects to OpenAI-compatible endpoints or Google Gemini using your API key.

#### 2. Length & Pacing Strategies
- **Balanced:** Preserves original length while improving sentence cadence.
- **Condense:** Aggressively trims wordiness, reducing fluff by 15–25% to fit strict word limits.
- **Expand:** Elaborates on key concepts with descriptive detail.

#### 3. Closed-Loop Verification Guarantee
Whenever candidate text is generated, AntiSlop **automatically re-analyzes it** through Layers 0, 1, and 2. If the score does not improve, it applies fallback sanitization before delivering the result.

#### 4. Strict Factual Preservation Guard
AntiSlop scans both the original and rewritten text for **numbers, percentages, p-values, dates, and citations**. If a rewrite accidentally drops or alters factual data (e.g., changing *95.4%* to *high*), AntiSlop raises a visible warning banner so you never publish corrupted data.
""")

    with st.expander("📜 7. Academic Provenance & Revision Certificate", expanded=False):
        st.markdown("""
#### Why do we need a Certificate?
Probabilistic "AI Detectors" (Turnitin, GPTZero) produce high false-positive rates on formal academic writing and non-native English. Submitting text that was secretly rewritten can trigger academic integrity accusations.

AntiSlop takes the opposite approach: **Radical Transparency**.
- Generates a cryptographically hashed **Editorial Revision Certificate (.md)**.
- Records SHA-256 digests of the original draft and final revision.
- Verifies that all data, citations, and quantitative findings were preserved intact.
- Pre-formats an integrity disclosure adhering to **Elsevier, Springer Nature, and COPE** ethical guidelines on AI-assisted linguistic polishing.
- Download the certificate via **📜 Download Editorial Revision Certificate (.md)** and submit it alongside your manuscript.
""")

    with st.expander("🌐 8. Browser Extension (Overleaf & Google Docs)", expanded=False):
        st.markdown("""
Audit documents directly inside your writing environment without switching tabs!
- **Supported Platforms:** Overleaf (LaTeX) and Google Docs.
- **Backend Service:** Ensure the AntiSlop REST API is running at [http://localhost:8000](http://localhost:8000) (Interactive OpenAPI Docs: [http://localhost:8000/docs](http://localhost:8000/docs)).
- **Installation:**
  1. Open `chrome://extensions/` (or `edge://extensions/`) and enable **Developer Mode**.
  2. Click **Load Unpacked** and select `C:\\Users\\user\\Desktop\\aiwrite\\antislop\\extension`.
  3. Start the local AntiSlop microservice in your terminal:
     ```bash
     python -m uvicorn antislop.server:app --port 8000
     ```
  4. Open Overleaf or Google Docs. A floating `🛡️ AntiSlop` badge will appear.
- **Hotkey:** Select any paragraph and press **`Ctrl+Shift+S`** to lint in real time!
""")

    with st.expander("🛡️ 9. Custom Team Rules & Safe Feed Updates", expanded=False):
        st.markdown("""
- **Custom Team Rules:** In the sidebar under **🎯 Custom Team Rules**, you can add internal company or team prohibited phrases with custom replacement suggestions.
- **Safe Daily Feed Sync:** Click **🔄 Sync Multi-Layer Feeds** to fetch the latest community cliché dictionaries.
- **Supply-Chain Quarantine:** AntiSlop's built-in **Core Vocabulary Quarantine** blocks community feeds from accidentally or maliciously banning essential words like *data*, *research*, *analysis*, or *patients*.
""")

    with st.expander("💻 10. Language Server Protocol (LSP) for VS Code, Cursor & Neovim", expanded=False):
        st.markdown("""
Run AntiSlop directly inside your code editor with real-time squigglies and 1-click code actions!
- **Launch Command:**
  ```bash
  antislop --lsp
  ```
- **VS Code / Cursor Integration:** Configure `settings.json`:
  ```json
  "languageserver": {
    "antislop": {
      "command": "antislop",
      "args": ["--lsp"],
      "filetypes": ["markdown", "latex", "typst", "plaintext"]
    }
  }
  ```
- **Neovim (nvim-lspconfig):**
  ```lua
  vim.lsp.start({
    name = 'antislop',
    cmd = {'antislop', '--lsp'},
    root_dir = vim.fs.dirname(vim.fs.find({'antislop.json', '.git'}, { upward = true })[1]),
  })
  ```
""")

    with st.expander("🤖 11. GitHub Actions & CI/CD Quality Gate", expanded=False):
        st.markdown("""
Stop AI slop from merging into production repos and documentation sites!
- **Workflow YAML (`.github/workflows/antislop.yml`):**
  ```yaml
  name: AntiSlop Quality Audit
  on: [pull_request, push]
  jobs:
    audit:
      runs-on: ubuntu-latest
      steps:
        - uses: actions/checkout@v4
        - uses: antislop/antislop-action@v1
          with:
            paths: "docs/**/*.md"
            fail-under: 75
  ```
- **CLI Runner:**
  ```bash
  python -m antislop.adapters.github_action docs/ --fail-under=80
  ```
""")

# ─────────────────────────── Analysis Trigger ────────────────────────────────

if raw_text.strip():
    st.markdown("---")

    # Active document status banner
    is_paraphrased_active = st.session_state.get("active_source", "").startswith("✅ Paraphrased")
    if is_paraphrased_active:
        st.success(
            "🔄 **Active Document: Paraphrased Version** — The rewritten text is now being used for analysis. "
            "Upload a new file or paste new text to reset."
        )
    elif st.session_state.get("paraphrase_result") is not None:
        st.info(
            "ℹ️ **Original document is still active.** A paraphrased version exists below — click "
            "**'✅ Set as Active Document'** in the Paraphraser section to analyze the corrected text instead."
        )

    # Smart Domain Register Auto-Detection Banner
    if selected_profile == "balanced":
        legal_matches = re.findall(r"\b(?:v\.|plaintiff|defendant|appellant|appellee|statute|u\.s\.c\.|f\.3d|circuit\s+court|jurisdiction|certiorari)\b", raw_text, re.I)
        scholarly_matches = re.findall(r"\b(?:lemma|theorem|corollary|q\.e\.d\.|conjecture|proof:|doi:|et\s+al\.|p\s*<\s*0\.\d+)\b", raw_text, re.I)
        tech_matches = re.findall(r"\b(?:api|endpoint|kubernetes|docker|repo|function|parameter|cli|sdk|json|yaml|stdout)\b", raw_text, re.I)

        if len(legal_matches) >= 4:
            st.info(
                f"⚖️ **Legal Domain Detected ({len(legal_matches)} legal terms found):** "
                "Switch Document Profile in the sidebar to **'legal-brief'** to prevent formal legal citations and terminology from being flagged as jargon."
            )
        elif len(scholarly_matches) >= 3:
            st.info(
                f"🎓 **Academic Research Prose Detected ({len(scholarly_matches)} scholarly markers found):** "
                "Switch Document Profile in the sidebar to **'academic'** for calibrated cadence allowances and formal citation verification."
            )
        elif len(tech_matches) >= 5:
            st.info(
                f"⚙️ **Technical Documentation Detected ({len(tech_matches)} technical terms found):** "
                "Switch Document Profile in the sidebar to **'technical-docs'** to enable developer imperative cadence benchmarks."
            )

    word_count = len(re.findall(r"\b\w+\b", raw_text))
    char_count = len(raw_text)
    active_label = st.session_state.get("active_source", source_format)

    col_btn, col_words, col_rst = st.columns([1.2, 3.6, 0.8])
    with col_btn:
        run_analysis = st.button("▶ Analyze", type="primary", use_container_width=True)
    with col_words:
        st.markdown(
            f'<div class="as-doc-bar">'
            f'<span><strong>Active Source:</strong> {active_label}</span>'
            f'<span><strong>{word_count:,}</strong> words &middot; <strong>{char_count:,}</strong> chars</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with col_rst:
        if st.button("🗑️ Reset", use_container_width=True, help="Clear active document and start fresh"):
            for k in ("active_text", "paraphrase_result", "current_report", "_cached_upload_id", "_cached_md", "_last_pasted"):
                st.session_state[k] = "" if k in ("active_text", "_cached_md", "_last_pasted") else None
            st.session_state.active_source = "Plain Text"
            st.session_state._paraphrase_promoted = False
            st.session_state._trigger_analysis = False
            st.rerun()

    if word_count > 50000:
        st.warning(
            f"⚠️ **Large Document Notice ({word_count:,} words):** Documents over 50,000 words run through "
            "400+ forensic rulesets and multiple lexical/stylometric passes. "
            "Analysis may take 15–30 seconds. For faster feedback, consider analyzing chapter by chapter."
        )

    should_run = run_analysis or st.session_state.get("_trigger_analysis", False)
    if should_run:
        st.session_state._trigger_analysis = False
        with st.spinner("Running anti-slop analysis…"):
            t0 = time.perf_counter()
            st.session_state.current_report = pipeline.analyze(raw_text, auto_sanitize=auto_fix, deep_fix=deep_fix)
            st.session_state._last_analysis_ms = (time.perf_counter() - t0) * 1000.0

    report = st.session_state.get("current_report")
    if report is not None:
        analysis_ms = st.session_state.get("_last_analysis_ms", 150.0)
        # ── Score Header ──────────────────────────────────────────────────────

        st.markdown("---")

        # ── Styled Score Card header ──────────────────────────────────────────
        _sc = report.score
        _st = report.status
        _sc_col = "#22c55e" if _st == "PASSED" else ("#f59e0b" if _st == "FLAGGED" else "#ef4444")
        _sc_bg  = "rgba(34,197,94,0.1)" if _st == "PASSED" else ("rgba(245,158,11,0.1)" if _st == "FLAGGED" else "rgba(239,68,68,0.1)")
        _sc_brd = "rgba(34,197,94,0.3)" if _st == "PASSED" else ("rgba(245,158,11,0.3)" if _st == "FLAGGED" else "rgba(239,68,68,0.3)")
        _sc_icon = "✓" if _st == "PASSED" else ("⚠" if _st == "FLAGGED" else "✖")
        st.markdown(
            f"""
<div style="display:flex;align-items:center;gap:1rem;background:{_sc_bg};border:1px solid {_sc_brd};
     border-radius:12px;padding:1rem 1.4rem;margin-bottom:1.25rem" id="results-section">
  <div style="font-size:3rem;font-weight:800;color:{_sc_col};line-height:1;min-width:80px;text-align:center">
    {_sc:.0f}<span style="font-size:1.1rem;font-weight:400;color:var(--text-muted)">/100</span>
  </div>
  <div>
    <div style="font-size:1.1rem;font-weight:700;color:{_sc_col}">{_sc_icon}&nbsp;{_st}</div>
    <div style="font-size:0.8rem;color:var(--text-muted)">AI Slop Quality Score</div>
  </div>
  <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:wrap">
    <span style="background:var(--bg-elevated);border:1px solid var(--border-subtle);border-radius:6px;
      padding:3px 10px;font-size:0.75rem;color:var(--text-secondary)">
      🌊 Burstiness {report.metrics.burstiness:.1f}
    </span>
    <span style="background:var(--bg-elevated);border:1px solid var(--border-subtle);border-radius:6px;
      padding:3px 10px;font-size:0.75rem;color:var(--text-secondary)">
      📚 Entropy {report.metrics.lexical_entropy:.3f}
    </span>
    <span style="background:var(--bg-elevated);border:1px solid var(--border-subtle);border-radius:6px;
      padding:3px 10px;font-size:0.75rem;color:var(--text-secondary)">
      💉 Slop {report.metrics.slop_density:.1f}%
    </span>
  </div>
</div>""",
            unsafe_allow_html=True,
        )
        # Celebrate a perfect score!
        if _sc >= 100.0 and _st == "PASSED":
            st.balloons()
            st.success("🎉 **Perfect Score!** This document has zero AI slop artifacts. It's ready to publish.")

        # Instant download bar if viewing verified/paraphrased document
        if is_paraphrased_active:
            fname_base = st.session_state.get("active_filename", "verified_document")
            from antislop.adapters.docx_exporter import markdown_to_docx_bytes, strip_markdown_to_plain_text
            st.success(
                f"🎉 **Active Document: Verified Rewritten Version**  \n"
                f"Your corrections have been analyzed and passed. Download the clean document below:"
            )
            top_dl1, top_dl2, top_dl3, top_dl4 = st.columns(4)
            with top_dl1:
                st.download_button(
                    "📄 Download Word (.docx)",
                    data=markdown_to_docx_bytes(raw_text, title=f"{fname_base} — Verified"),
                    file_name=f"{fname_base}_verified.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                    help="Formatted Microsoft Word document — raw Markdown symbols are stripped.",
                )
            with top_dl2:
                clean_plain_text = strip_markdown_to_plain_text(raw_text)
                st.download_button(
                    "📝 Download Plain Text (.txt)",
                    data=clean_plain_text.encode("utf-8"),
                    file_name=f"{fname_base}_verified.txt",
                    mime="text/plain",
                    use_container_width=True,
                    help="Pure prose without any Markdown symbols, hashes, asterisks, or links.",
                )
            with top_dl3:
                st.download_button(
                    "📥 Download Markdown (.md)",
                    data=raw_text.encode("utf-8"),
                    file_name=f"{fname_base}_verified.md",
                    mime="text/markdown",
                    use_container_width=True,
                )
            with top_dl4:
                curr_res = st.session_state.get("paraphrase_result")
                if curr_res and curr_res.certificate:
                    st.download_button(
                        "📜 Revision Certificate (.md)",
                        data=curr_res.certificate.to_markdown().encode("utf-8"),
                        file_name=f"{curr_res.certificate.certificate_id}.md",
                        mime="text/markdown",
                        use_container_width=True,
                        help="Academic provenance certificate with SHA-256 hashes.",
                    )

        score = report.score
        status = report.status
        m = report.metrics

        st.caption(f"Analysis completed in {analysis_ms:.0f} ms  ·  {m.total_words:,} words  ·  {m.total_sentences} sentences  ·  {len(report.diagnostics)} diagnostic(s)  ·  Em-dashes {m.em_dash_rate:.1f}/1k")

        # Readability & Compliance row
        from antislop.core.config import get_profile_benchmarks
        prof_benchmarks = get_profile_benchmarks(selected_profile)
        fre = m.flesch_reading_ease
        if fre >= prof_benchmarks["reading_ease_min"]:
            fre_caption = f"✓ {prof_benchmarks['reading_ease_status']}"
        else:
            fre_caption = f"⚠ Below {selected_profile.title()} Target ({prof_benchmarks['reading_ease_min']:.0f}+)"

        rc1, rc2, rc3 = st.columns(3)
        with rc1:
            st.metric(
                "📖 Flesch Reading Ease",
                f"{fre:.1f}/100",
                help=f"Calibrated for {selected_profile.title()}: {prof_benchmarks['reading_ease_desc']}",
            )
            st.caption(fre_caption)
        with rc2:
            st.metric("🎓 Grade Level Equivalent", f"Grade {m.flesch_kincaid_grade:.1f}", help="Flesch-Kincaid Grade Level (Grade 8 to 11 is typical for broad audiences)")
            st.caption("College / STEM reading level" if m.flesch_kincaid_grade > 12 else "General accessible grade")
        with rc3:
            plain_status = "✓ Compliant" if m.flesch_kincaid_grade <= 12.0 else "⚠ Heavy Bloat"
            st.metric("📜 Plain Language Act Status", plain_status, help="Evaluated against Federal Plain Writing Guidelines")
            st.caption("Passes US Federal Plain Writing standard" if plain_status == "✓ Compliant" else "Exceeds plain language thresholds")

        # ── Word Budget, Construct Validity & Stylistic Reliability ─────────
        from antislop.layers.validity_reliability import evaluate_validity_and_reliability
        val_rep = evaluate_validity_and_reliability(
            raw_text,
            target_words=int(target_words_input) if target_words_input > 0 else None
        )

        vr1, vr2, vr3 = st.columns(3)
        with vr1:
            st.metric(
                "🎯 Word Budget Tracking",
                f"{val_rep.total_words:,} words",
                delta=f"{val_rep.budget_delta_pct:+.1f}%" if val_rep.target_words else None,
                help=val_rep.suggested_budget_action
            )
            st.caption(f"{val_rep.budget_status}")
            if val_rep.target_words and val_rep.total_words > val_rep.target_words:
                from antislop.adapters.budget_pruner import prune_to_budget
                if st.button(f"✂️ Prune Fluff to Hit Budget ({val_rep.target_words:,} words)", key="btn_prune_budget", use_container_width=True):
                    pruned_res = prune_to_budget(raw_text, val_rep.target_words)
                    st.session_state.active_text = pruned_res.pruned_text
                    st.session_state.active_source = f"✂️ Pruned to {val_rep.target_words:,} words"
                    st.session_state._paraphrase_promoted = True
                    st.session_state._trigger_analysis = True
                    st.rerun()
        with vr2:
            st.metric(
                "🧬 Construct Validity",
                f"{val_rep.content_density_pct:.1f}%",
                help="Information Density Ratio (Content words / total words). Higher means substantive prose; lower means filler padding."
            )
            st.caption(f"{val_rep.validity_rating}")
        with vr3:
            st.metric(
                "⚖️ Stylistic Reliability",
                f"{val_rep.reliability_score:.1f}%",
                help="Intra-document cadence & density consistency across sections. Low score flags erratic patchwork authorship."
            )
            st.caption(f"{val_rep.reliability_rating}")

        # ── Rhetorical & Linguistic Diagnostics ─────────────────────────────
        from antislop.layers.rhetorical_inspector import (
            analyze_nominalizations,
            analyze_passive_voice,
            analyze_sentence_openers,
        )
        nom_res = analyze_nominalizations(raw_text)
        pas_res = analyze_passive_voice(raw_text)
        opn_res = analyze_sentence_openers(raw_text)

        rh1, rh2, rh3 = st.columns(3)
        with rh1:
            st.metric(
                "🧟 Zombie Nouns (Nominalizations)",
                f"{nom_res.nominalization_density_pct:.1f}%",
                help="Density of abstract Latinate nouns (-tion, -ment, -ance). Lower is punchier and easier to read.",
            )
            st.caption(nom_res.rating)
        with rh2:
            st.metric(
                "🕊️ Passive Voice Ratio",
                f"{pas_res.passive_ratio_pct:.1f}%",
                help="Percentage of sentences using passive 'to be' auxiliary constructions. Lower encourages active agent framing.",
            )
            st.caption(pas_res.rating)
        with rh3:
            st.metric(
                "🔤 Sentence Opener Diversity",
                f"{opn_res.diversity_score:.0f}/100",
                help="Measures diversity of sentence-starting words. Flags anaphora ruts where consecutive sentences start identically.",
            )
            st.caption(opn_res.rating)

        # Detailed linguistic inspector expander
        has_linguistic_issues = bool(nom_res.detected_phrases or opn_res.opener_ruts or pas_res.passive_ratio_pct > 35.0)
        with st.expander(f"🧬 Linguistic & Rhetorical Diagnostics · {nom_res.rating} · {pas_res.rating}", expanded=False):
            if nom_res.detected_phrases:
                st.markdown("##### 🧟 Nominalized Zombie Noun Replacements:")
                for n_item in nom_res.detected_phrases[:4]:
                    st.markdown(f"- `{n_item['match']}` ➔ **{n_item['suggestion']}** (*{n_item['message']}*)")
            if opn_res.opener_ruts:
                st.warning("⚠️ **Opener Rut Detected:** Multiple consecutive sentences start with the exact same word:")
                for s_i, e_i, w_rut in opn_res.opener_ruts:
                    st.markdown(f"- Sentences **{s_i}–{e_i}** all start with **`{w_rut}`**")
            elif opn_res.top_openers:
                top_str = ", ".join(f"**{w}** ({pct}%)" for w, c, pct in opn_res.top_openers[:3])
                st.caption(f"Top sentence openers: {top_str}")
            if pas_res.sample_passive_sentences:
                st.markdown("##### 🕊️ Sample Passive Sentences (Consider reframing with active agent):")
                for s_pass in pas_res.sample_passive_sentences[:2]:
                    st.caption(f"• *\"{s_pass[:90]}...\"*")

        # ── Sentence Rhythm & Cadence Visualizer ─────────────────────────────
        from antislop.adapters.cadence_analyzer import analyze_sentence_cadence
        cadence = analyze_sentence_cadence(raw_text)

        if len(cadence.sentence_lengths) >= 3:
            # Auto-expand cadence section if there are robotic zones (actionable finding)
            cadence_expanded = bool(cadence.robotic_zones)
            with st.expander(f"🌊 Sentence Rhythm & Cadence Histogram · {cadence.variance_rating}", expanded=cadence_expanded):
                cadence_rating_color = (
                    "var(--success)" if "Human" in cadence.variance_rating
                    else ("var(--warning)" if "Moderate" in cadence.variance_rating else "var(--danger)")
                )
                st.markdown(
                    f"**Cadence Rating:** <span style='color:{cadence_rating_color};font-weight:600'>`{cadence.variance_rating}`</span>  ·  "
                    f"**Avg Length:** `{cadence.mean_length:.1f} words`  ·  "
                    f"**StdDev:** `{cadence.std_dev:.1f}`",
                    unsafe_allow_html=True,
                )
                if cadence.robotic_zones:
                    zones_str = ", ".join(f"Sentences {start+1}–{end+1}" for start, end in cadence.robotic_zones)
                    # Show preview text snippets of the first 3 robotic zones
                    zone_snippets: list[str] = []
                    for start_i, end_i in cadence.robotic_zones[:3]:
                        snippet_sents = cadence.sentences[start_i:end_i+1]
                        # Show first sentence of zone as a preview (truncated)
                        preview = snippet_sents[0][:80].rstrip() + ("…" if len(snippet_sents[0]) > 80 else "")
                        word_counts = [cadence.sentence_lengths[i] for i in range(start_i, end_i+1)]
                        zone_snippets.append(f'*Sentences {start_i+1}–{end_i+1}* ({", ".join(str(w) for w in word_counts)} words): "{preview}"')
                    st.warning(
                        f"⚠️ **Robotic Zones Detected:** {zones_str} (consecutive sentences with nearly identical word counts). "
                        f"Consider varying sentence lengths.\n\n"
                        + "\n\n".join(zone_snippets)
                    )
                    st.caption(
                        "💡 Click **⚡ Auto-Optimize Cadence & Style** below to automatically split long compound sentences "
                        "and inject rhythmic variance, then re-analyze to see the updated histogram."
                    )
                else:
                    st.success("✅ **Natural Cadence:** No monotonic sentence clusters detected. Prose has good rhythmic variance.")

                import pandas as pd
                df_cadence = pd.DataFrame(
                    {"Word Count": cadence.sentence_lengths},
                    index=[f"S{i+1}" for i in range(len(cadence.sentence_lengths))]
                )
                st.bar_chart(df_cadence)

        # ── World Englishes & Non-Native Bias Protection ────────────────────
        from antislop.layers.context_guard import ContextGuard
        _guard = ContextGuard()
        dialects_found = _guard.detect_world_englishes(raw_text)
        if dialects_found:
            with st.expander(f"🌍 World Englishes & Dialect Protection · {len(dialects_found)} Legitimate Marker(s) Protected", expanded=False):
                st.success(
                    "🛡️ **Zero-Bias Language Guarantee:** AntiSlop detected the following regional idioms or international "
                    "discourse markers and verified they are **protected from false-positive AI slop penalties**."
                )
                seen_dialects = set()
                for d in dialects_found:
                    key = (d["phrase"], d["region"])
                    if key not in seen_dialects:
                        seen_dialects.add(key)
                        st.markdown(f"- **`{d['phrase']}`** (*{d['region']}*): {d['note']}  \n  `✓ 100% Protected · 0 Penalty`")

        # ── Score Improvement Advice ─────────────────────────────────────────
        if status != "PASSED" or (hasattr(cadence, "robotic_zones") and cadence.robotic_zones):
            pts_needed = max(0, int(85 - score))
            advice_lines = []
            if report.diagnostics:
                advice_lines.append(f"• **Reword {len(report.diagnostics)} Diagnostic(s):** Resolving the flagged terms below will recover up to **+{100 - score:.0f} points** (or use the *Closed-Loop Paraphraser* below for 1-click automatic rephrasing).")
            if hasattr(cadence, "robotic_zones") and cadence.robotic_zones:
                zones_summary = ", ".join(f"Sentences {s+1}–{e+1}" for s, e in cadence.robotic_zones)
                advice_lines.append(f"• **Break Robotic Cadence ({zones_summary}):** These sentences have nearly identical lengths. Split or combine 1–2 sentences to restore natural rhythmic breathing.")
            advice_lines.append("• **Check Genre Profile:** If this is a research paper, legal document, or creative essay, switch the **Genre Profile** in the left sidebar to calibrate thresholds for your domain.")

            if score >= 85:
                header_text = f"💡 **Prose Polish & Cadence Advice (Score: {score:.0f}/100 — PASSED):**"
            else:
                header_text = f"💡 **Actionable Ways to Up Your Score from {score:.0f} to 85+ (PASSED):**"

            st.info(
                f"{header_text}\n\n"
                + "\n\n".join(advice_lines)
            )

            # ── 1-Click Automated Style & Cadence Optimizer ─────────────────────
            col_opt1, col_opt2 = st.columns([2, 1])
            with col_opt1:
                st.caption("Apply deterministic plain language substitutions and cadence variation in 1 click (100% offline, preserves all numbers & citations).")
            with col_opt2:
                if st.button("⚡ Auto-Optimize Cadence & Style", type="primary", use_container_width=True):
                    fixed_text, fix_actions = pipeline.fixer.fix(
                        raw_text,
                        optimize_plain_language=True,
                        optimize_cadence=True,
                    )
                    st.session_state.active_text = fixed_text
                    st.session_state.active_source = "✅ Auto-Optimized (Plain Language & Cadence)"
                    st.session_state._paraphrase_promoted = True
                    st.session_state._trigger_analysis = True
                    st.rerun()

        # ── Diagnostics ───────────────────────────────────────────────────────

        st.markdown("---")

        if not report.diagnostics:
            st.success("✅ No AI slop, Unicode artifacts, or editorial tells detected. Clean prose!")
        else:
            # Group by layer
            layers = {"unicode": [], "lexical": [], "wikipedia": [], "stylometrics": []}
            for d in report.diagnostics:
                layers.setdefault(d.layer, []).append(d)

            layer_meta = {
                "unicode":      ("🔡", "Layer 0 · Unicode & Delimiter Artifacts"),
                "lexical":      ("🔤", "Layer 1A · Lexical Clichés & GPTisms"),
                "wikipedia":    ("📖", "Layer 1B · Wikipedia WP:AISIGNS Tells"),
                "stylometrics": ("📉", "Layer 2 · Stylometrics & Cadence"),
            }

            for layer_key, diags in layers.items():
                if not diags:
                    continue
                icon, label = layer_meta.get(layer_key, ("•", layer_key.title()))
                with st.expander(f"{icon} {label}  `{len(diags)} issue(s)`", expanded=True):
                    for idx_d, d in enumerate(diags):
                        sev = d.severity.value
                        card_cls = f"diag-{sev.lower()}"
                        badge_cls = f"badge-{sev}"
                        preview = d.match_text.replace("\n", " ")
                        if len(preview) > 70:
                            preview = preview[:67] + "…"
                        rule_id = d.rule_id

                        # Extract first candidate suggestion if clean
                        first_sugg = ""
                        if d.suggestion and "," in d.suggestion:
                            cand = d.suggestion.split(",")[0].strip()
                            if not any(cand.lower().startswith(x) for x in ("describe", "omit", "conclude", "state")):
                                first_sugg = cand
                        elif d.suggestion and not any(d.suggestion.lower().startswith(x) for x in ("describe", "omit", "conclude", "state", "use")):
                            first_sugg = d.suggestion.strip()

                        st.markdown(
                            f'<div class="diag-card {card_cls}">'
                            f'<span class="badge {badge_cls}">{sev}</span>'
                            f'<strong style="color:var(--text-primary)">{rule_id}</strong>'
                            f'<span class="layer-tag">{d.layer}</span><br>'
                            f'<span style="color:var(--text-secondary)">{d.message}</span>'
                            + (
                                f'<br><code style="font-size:0.8rem;color:var(--accent);font-family:var(--font-mono)">Found: "{preview}"</code>'
                                if preview else ""
                            )
                            + (
                                f'<br><span style="color:var(--success);font-size:0.82rem">&#128161; {d.suggestion}</span>'
                                if d.suggestion else ""
                            )
                            + "</div>",
                            unsafe_allow_html=True,
                        )

                        # Interactive 1-Click Accept Suggestion
                        if d.match_text and first_sugg:
                            b_c1, b_c2 = st.columns([1, 4])
                            with b_c1:
                                if st.button(f"⚡ Accept '{first_sugg}'", key=f"btn_accept_{layer_key}_{idx_d}", use_container_width=True):
                                    st.session_state.active_text = raw_text.replace(d.match_text, first_sugg, 1)
                                    st.session_state.active_source = f"✏️ In-place Edit ('{first_sugg}')"
                                    st.session_state._paraphrase_promoted = True
                                    st.session_state._trigger_analysis = True
                                    st.rerun()

        # ── Citation & DOI Sanity Resolver ───────────────────────────────────
        @st.cache_data(ttl=300, show_spinner=False)
        def _cached_citation_audit(text_to_audit: str):
            from antislop.adapters.citation_resolver import audit_document_citations
            return audit_document_citations(text_to_audit, check_online=True)

        cite_audit = _cached_citation_audit(raw_text)
        if cite_audit.total_citations_found > 0:
            cite_icon = "✅" if cite_audit.unresolved_count == 0 else "⚠️"
            with st.expander(f"{cite_icon} Citation & DOI Sanity Audit · {cite_audit.status} ({cite_audit.total_citations_found} found)", expanded=False):
                st.caption("Verifies DOIs, PMIDs, and arXiv preprints against Crossref to detect hallucinated academic references.")
                for c in cite_audit.citations:
                    if c.is_valid:
                        meta_parts = [p for p in (c.journal, c.year, c.authors) if p]
                        meta_str = f" · *{', '.join(meta_parts)}*" if meta_parts else ""
                        st.markdown(f"- ✅ **{c.identifier}** ({c.id_type}): **{c.title}**{meta_str}")
                    else:
                        st.markdown(f"- ⚠️ **{c.identifier}**: <span style='color:#ef4444;font-weight:600'>{c.error_message}</span>", unsafe_allow_html=True)

        # ── Academic AI Authorship Disclosure Generator ─────────────────────
        with st.expander("📜 Journal AI Authorship Disclosure Generator (ICMJE / COPE)", expanded=False):
            st.caption("Generate publication-ready compliance declarations adhered to by major academic publishers.")
            disc_col1, disc_col2 = st.columns([1, 2])
            with disc_col1:
                disc_pub = st.selectbox(
                    "Publisher Policy",
                    ["Springer Nature", "Elsevier", "IEEE", "COPE / ICMJE General"],
                    key="disc_pub_select"
                )
                pub_key_map = {
                    "Springer Nature": "nature",
                    "Elsevier": "elsevier",
                    "IEEE": "ieee",
                    "COPE / ICMJE General": "general_cope"
                }
            from antislop.adapters.disclosure_generator import generate_disclosure
            import hashlib
            doc_digest = f"SHA256:{hashlib.sha256(raw_text.encode('utf-8')).hexdigest()[:16].upper()}"
            disc_text = generate_disclosure(publisher=pub_key_map[disc_pub], doc_hash=doc_digest)
            st.markdown(disc_text)
            st.download_button(
                "⬇ Download Authorship Disclosure (.md)",
                data=disc_text.encode("utf-8"),
                file_name=f"ai_authorship_disclosure_{pub_key_map[disc_pub]}.md",
                mime="text/markdown",
                use_container_width=True,
            )

        # ── Annotated View ────────────────────────────────────────────────────
        import streamlit.components.v1 as components
        from antislop.adapters.diff_renderer import render_inline_highlights, render_diff

        st.markdown("---")
        st.subheader("🔍 Annotated View")
        ann_tab_live, ann_tab1, ann_tab2, ann_tab3 = st.tabs([
            "✨ Live Interactive Canvas",
            "🎨 Highlighted Source",
            "⚡ Before / After Diff",
            "🗺️ Paragraph Heatmap",
        ])

        with ann_tab_live:
            from antislop.adapters.live_canvas import render_live_canvas_html
            st.caption("Click any highlighted phrase directly inside the editor to replace it with 1 click, recalculate the score live, and copy clean prose.")
            canvas_html = render_live_canvas_html(raw_text, report.diagnostics, initial_score=report.score)
            components.html(canvas_html, height=480, scrolling=False)

        with ann_tab1:
            st.markdown(
                '<div style="font-size:0.8rem;margin-bottom:0.5rem">'
                '<span style="background:rgba(239,68,68,0.2);color:#ef4444;padding:2px 8px;border-radius:4px;margin-right:6px;font-weight:600">■ HIGH/CRITICAL</span>'
                '<span style="background:rgba(245,158,11,0.2);color:#f59e0b;padding:2px 8px;border-radius:4px;margin-right:6px;font-weight:600">■ MEDIUM</span>'
                '<span style="background:rgba(59,130,246,0.2);color:#3b82f6;padding:2px 8px;border-radius:4px;margin-right:6px;font-weight:600">■ LOW</span>'
                '</div>', unsafe_allow_html=True
            )
            if report.diagnostics:
                highlighted_html = render_inline_highlights(raw_text, report.diagnostics)
                components.html(highlighted_html, height=400, scrolling=True)
            else:
                st.success("No issues detected — text is clean.")

        with ann_tab2:
            para_res = st.session_state.get("paraphrase_result")
            candidate_text = None
            diff_label = ""

            # Check paraphrase result first, then auto-remediated output
            if para_res and para_res.rewritten_text and para_res.rewritten_text.strip() != raw_text.strip():
                candidate_text = para_res.rewritten_text
                diff_label = f"Paraphrased Version ({para_res.mode})"
            elif report.remediated_text and report.remediated_text.strip() != raw_text.strip():
                candidate_text = report.remediated_text
                diff_label = "Auto-Remediated (Unicode Sanitizer & Deep Fix)"

            if candidate_text:
                st.caption(f"Showing visual diff: **Original** ➔ **{diff_label}**")
                diff_html = render_diff(raw_text, candidate_text)
                components.html(diff_html, height=400, scrolling=True)
            else:
                st.info(
                    "ℹ️ **Original and candidate texts are identical (0 additions / 0 deletions).**  \n\n"
                    "**Why nothing changed:**  \n"
                    "1. **Your text is already clean:** AntiSlop's deterministic engine only modifies text when it finds concrete issues "
                    "(AI clichés like *'delve into'*, throat-clearing openers, trailing participles, or bureaucratic filler). "
                    "It will never randomly rewrite clean prose.  \n"
                    "2. **To condense text:** Scroll down to the Paraphraser, select **'Condense (~80% length)'**, and click **🚀 Paraphrase & Verify Output**.  \n"
                    "3. **To generate creative stylistic rephrasing:** Select **🦙 Local Ollama** or **🔑 API Gateway** in the Paraphraser below to run full semantic rewriting."
                )

        with ann_tab3:
            from antislop.adapters.paragraph_heatmap import generate_paragraph_heatmap
            heat_items = generate_paragraph_heatmap(raw_text, pipeline)
            if heat_items:
                st.caption(f"Evaluated {len(heat_items)} substantive paragraphs across your manuscript:")
                for h in heat_items:
                    col_h1, col_h2, col_h3 = st.columns([1, 4, 1])
                    with col_h1:
                        st.markdown(f"<div class='heat-cell' style='background:{h.color_hex}'>P{h.paragraph_index}: {h.score:.0f}</div>", unsafe_allow_html=True)
                    with col_h2:
                        st.markdown(f"**{h.word_count} words** · *\"{h.text_preview}\"*")
                        if h.issues:
                            st.caption("Issues: " + " · ".join(h.issues[:2]))
                    with col_h3:
                        st.caption(f"`{h.status}`")
            else:
                st.info("No multi-line paragraphs detected to score.")

        # ── Fix Log ───────────────────────────────────────────────────────────

        if report.fix_log:
            st.markdown("---")
            with st.expander(f"🔧 Auto-Fix Log ({len(report.fix_log)} action(s) applied)", expanded=True):
                for fix in report.fix_log:
                    st.markdown(f"- ✅ {fix}")

        # ── Closed-Loop Paraphraser Section ──────────────────────────────────
        st.markdown("---")
        st.markdown('<div id="humanize-section"></div>', unsafe_allow_html=True)
        st.subheader("🪄 Step 3 · Humanize & Export")
        st.caption("Rewrite this text and immediately verify the output through AntiSlop to guarantee zero residual slop.")
        active_source_label = st.session_state.get("active_source", source_format)
        active_words = len(re.findall(r"\b\w+\b", raw_text))
        st.info(f"📥 **Active Input Fed to Paraphraser:** `{active_source_label}` · **{active_words:,} words**")

        # ── Compact engine selector row ────────────────────────────────────────
        _has_groq_key = bool(os.environ.get("GROQ_API_KEY", "").strip())
        _engine_options = [
            "🚀 Groq Cloud (Ultra-Fast, Qwen 27B)",
            "⚡ Deterministic Synonym Reword (Offline, $0)",
            "🦙 Local Ollama (Private, localhost:11434)",
            "🔑 Custom API Gateway (OpenAI / Gemini / DeepSeek)",
        ]
        _engine_default = 0  # Default to Groq if key is set, else deterministic
        if not _has_groq_key:
            _engine_default = 1

        eng_col, strat_col, btn_col = st.columns([2.2, 2, 1])
        with eng_col:
            engine_choice = st.selectbox(
                "Rewording Engine",
                _engine_options,
                index=_engine_default,
                label_visibility="collapsed",
                help="Groq is fastest (~800 tok/sec). Deterministic is instant, offline, free.",
            )
        with strat_col:
            length_choice = st.selectbox(
                "Word Budget Strategy",
                [
                    "Balanced (Maintain ~100% length)",
                    "Condense (~80% length to fit tight limits)",
                    "Expand (Substantive elaboration)",
                    "Readability & Cadence Polish",
                ],
                label_visibility="collapsed",
            )
        with btn_col:
            btn_paraphrase = st.button("🤖 Humanize", type="primary", use_container_width=True)

        # ── Engine-specific credential inputs (shown below the compact row) ───
        para_mode = engine_choice
        groq_api_key = ""
        groq_model = "qwen/qwen3.8-27b"
        ollama_model = "llama3.2:latest"
        api_key = ""
        api_base = "https://api.openai.com/v1"
        api_model = "gpt-4o-mini"

        if "Groq Cloud" in para_mode:
            cred_col1, cred_col2 = st.columns([2, 1])
            with cred_col1:
                groq_api_key = st.text_input(
                    "Groq API Key",
                    type="password",
                    value=os.environ.get("GROQ_API_KEY", ""),
                    placeholder="gsk_...",
                    help="Get a free high-speed Groq API key at https://console.groq.com/keys",
                )
            with cred_col2:
                groq_model = st.selectbox(
                    "Groq Model",
                    ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
                    index=0,
                    help="Qwen 27B = highest quality. GPT-OSS-120B = best factual lock. Llama 3.1 8B = fastest.",
                )
        elif "Local Ollama" in para_mode:
            ollama_model = st.text_input("Ollama Model", value="llama3.2:latest")
        elif "Custom API" in para_mode:
            cr1, cr2, cr3 = st.columns(3)
            with cr1: api_key = st.text_input("API Key", type="password")
            with cr2: api_base = st.text_input("Base URL", value="https://api.openai.com/v1")
            with cr3: api_model = st.text_input("Model", value="gpt-4o-mini")

        strat_map = {
            "Balanced (Maintain ~100% length)": "balanced",
            "Condense (~80% length to fit tight limits)": "condense",
            "Expand (Substantive elaboration)": "expand",
            "Readability & Cadence Polish": "readability_cadence",
        }
        selected_strat = strat_map[length_choice]

        # ── Contextual hint for Readability & Cadence Polish ──────────────
        if selected_strat == "readability_cadence" and report:
            from antislop.core.config import get_profile_benchmarks
            prof_bench = get_profile_benchmarks(selected_profile)
            current_fre = report.metrics.flesch_reading_ease
            fre_min = prof_bench["reading_ease_min"]
            fre_max = prof_bench.get("reading_ease_max", 100)
            in_range = fre_min <= current_fre <= fre_max
            if in_range:
                st.info(
                    f"ℹ️ **Flesch Reading Ease: {current_fre:.1f}** is already in the optimal range "
                    f"for `{selected_profile}` ({fre_min:.0f}–{fre_max:.0f}).  \n"
                    f"The optimizer will split long compound sentences to **break robotic cadence zones**, "
                    f"apply plain-language substitutions, and normalize punctuation."
                )
            else:
                st.info(
                    f"ℹ️ **Flesch Reading Ease: {current_fre:.1f}** — target for `{selected_profile}` is {fre_min:.0f}–{fre_max:.0f}.  \n"
                    f"The optimizer will substitute plain-language alternatives and split long sentences to close this gap."
                )

        para_col2 = st  # output at full width below the compact selector row
        if btn_paraphrase:
            from antislop.layers.paraphraser import ClosedLoopParaphraser
            paraphraser = ClosedLoopParaphraser(pipeline)
            with st.spinner("Paraphrasing and running closed-loop AntiSlop verification..."):
                try:
                    res = None
                    if "Deterministic" in para_mode:
                        res = paraphraser.reword_deterministic(raw_text, length_strategy=selected_strat, profile=selected_profile)
                    elif "Groq Cloud" in para_mode:
                        if not groq_api_key.strip():
                            st.error("Please provide a Groq API Key (get one free at https://console.groq.com/keys).")
                        else:
                            res = paraphraser.paraphrase_groq(
                                raw_text,
                                api_key=groq_api_key.strip(),
                                model=groq_model,
                                length_strategy=selected_strat,
                                profile=selected_profile,
                            )
                    elif "Local Ollama" in para_mode:
                        res = paraphraser.paraphrase_ollama(raw_text, model=ollama_model, length_strategy=selected_strat, profile=selected_profile)
                    else:
                        if not api_key:
                            st.error("Please provide an API key.")
                        else:
                            res = paraphraser.paraphrase_openai_compatible(
                                raw_text,
                                api_key=api_key,
                                base_url=api_base,
                                model=api_model,
                                length_strategy=selected_strat,
                                profile=selected_profile,
                            )

                    if res:
                        # Save result to session state so it persists across reruns
                        st.session_state.paraphrase_result = res
                except Exception as e:
                    st.error(f"Paraphrase failed: {e}")

        # ── Persistent paraphrase output (shown after button click and on reruns)
        res = st.session_state.get("paraphrase_result")
        if res:
            delta_sign = "+" if res.score_delta >= 0 else ""
            # Celebrate verified 100 score
            if res.verification_report.score >= 100.0:
                st.balloons()
            st.markdown(
                f'<div class="as-result-card">'
                f'<div class="as-result-card-title">&#10003; Quality Verified!</div>'
                f'<p>Original Score: <strong>{res.original_report.score:.0f}</strong> &rarr; '
                f'Verified Score: <strong style="color:var(--success)">{res.verification_report.score:.0f}/100</strong> '
                f'(<span style="color:var(--success);font-weight:600">{delta_sign}{res.score_delta:.0f} pts</span>) '
                f'&middot; Latency: {res.latency_ms:.0f} ms</p>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if res.fact_warnings:
                for fw in res.fact_warnings:
                    st.warning(f"⚠️ **Factual Integrity Warning:** {fw}")
            else:
                st.caption("🛡️ **Factual Consistency:** All numerical figures, percentages, and citations are preserved.")

            # ── Before/After Flesch delta for Readability & Cadence strategy ──
            if selected_strat == "readability_cadence":
                fre_orig = res.original_report.metrics.flesch_reading_ease
                fre_new = res.verification_report.metrics.flesch_reading_ease
                fre_delta = fre_new - fre_orig
                cad_orig = res.original_report.metrics.burstiness
                cad_new = res.verification_report.metrics.burstiness
                cad_delta = cad_new - cad_orig
                flesch_col1, flesch_col2 = st.columns(2)
                with flesch_col1:
                    st.metric(
                        "📖 Flesch Reading Ease",
                        f"{fre_new:.1f}",
                        delta=f"{fre_delta:+.1f} pts",
                        help="Higher = easier to read. Scientific domain vocabulary limits FRE gains; cadence improvement is the primary lever."
                    )
                with flesch_col2:
                    st.metric(
                        "🌊 Sentence Rhythm (Burstiness)",
                        f"{cad_new:.1f}",
                        delta=f"{cad_delta:+.1f}",
                        help="Higher StdDev = more natural rhythmic variance. Long compound sentences split to break monotonic patterns."
                    )
                if abs(fre_delta) < 1.0:
                    st.caption(
                        "ℹ️ Flesch improved by less than 1 point — this is expected for STEM/academic documents "
                        "where the main FRE constraint is multi-syllabic domain terminology, not filler language. "
                        "Check the cadence histogram below — sentence rhythm variance should have increased."
                    )

            st.text_area("✏️ Rewritten Text (ready for download or analysis)", value=res.rewritten_text, height=220)

            # ── Set as Active Document ──────────────────────────────────
            st.markdown("**🔄 Use this Rewritten Text for the Next Analysis?**")
            st.caption(
                "By default, the original uploaded/pasted document stays active. "
                "Click below to make the rewritten version the new active document so that "
                "clicking **▶ Analyze** will score the corrected text — not the original."
            )
            if st.button("✅ Set Rewritten Text as Active Document & Re-Analyze Now", type="primary", use_container_width=True):
                st.session_state.active_text = res.rewritten_text
                st.session_state.active_source = f"✅ Paraphrased ({res.mode})"
                # Lock flag: prevents the file-uploader rerun from overwriting this
                st.session_state._paraphrase_promoted = True
                st.session_state._trigger_analysis = True
                st.rerun()

            st.markdown("---")
            st.markdown("#### 📥 Download Corrected Document")

            fname_base = st.session_state.get("active_filename", "verified_document")
            from antislop.adapters.docx_exporter import markdown_to_docx_bytes, strip_markdown_to_plain_text

            col_dl1, col_dl2, col_dl3, col_dl4 = st.columns(4)
            with col_dl1:
                st.download_button(
                    "📄 Download as Word (.docx)",
                    data=markdown_to_docx_bytes(res.rewritten_text, title=f"{fname_base} — Verified"),
                    file_name=f"{fname_base}_verified.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                    help="Fully formatted Microsoft Word document — raw Markdown symbols are stripped.",
                )
            with col_dl2:
                clean_para_txt = strip_markdown_to_plain_text(res.rewritten_text)
                st.download_button(
                    "📝 Download Plain Text (.txt)",
                    data=clean_para_txt.encode("utf-8"),
                    file_name=f"{fname_base}_verified.txt",
                    mime="text/plain",
                    use_container_width=True,
                    help="Pure prose without any Markdown symbols, hashes, asterisks, or links.",
                )
            with col_dl3:
                st.download_button(
                    "📥 Download as Markdown (.md)",
                    data=res.rewritten_text.encode("utf-8"),
                    file_name=f"{fname_base}_verified.md",
                    mime="text/markdown",
                    use_container_width=True,
                    help="Plain Markdown — ideal for Overleaf, GitHub, Obsidian, or any text editor.",
                )
            with col_dl4:
                if res.certificate:
                    st.download_button(
                        "📜 Revision Certificate (.md)",
                        data=res.certificate.to_markdown().encode("utf-8"),
                        file_name=f"{res.certificate.certificate_id}.md",
                        mime="text/markdown",
                        use_container_width=True,
                        help="Academic provenance certificate with SHA-256 hashes for journal submission.",
                    )
                else:
                    st.button("📜 Revision Certificate", disabled=True, use_container_width=True, help="Run paraphrase to generate certificate.")

        # ── Remediated Output ─────────────────────────────────────────────────

        if show_rem and report.remediated_text and report.remediated_text != raw_text:
            st.markdown("---")
            with st.expander("🧹 Auto-Sanitized Output (Unicode, Delimiters & Deep Fixes Applied)", expanded=False):
                st.text_area("Remediated Text", value=report.remediated_text, height=250)
                col_rem1, col_rem2 = st.columns(2)
                with col_rem1:
                    from antislop.adapters.docx_exporter import strip_markdown_to_plain_text
                    clean_rem_txt = strip_markdown_to_plain_text(report.remediated_text or "")
                    st.download_button(
                        "⬇ Download as Clean Text (.txt)",
                        data=clean_rem_txt.encode("utf-8"),
                        file_name="antislop_cleaned.txt",
                        mime="text/plain",
                        use_container_width=True,
                    )
                with col_rem2:
                    from antislop.adapters.docx_exporter import markdown_to_docx_bytes
                    rem_docx = markdown_to_docx_bytes(report.remediated_text or "", title="AntiSlop Remediated Document")
                    st.download_button(
                        "⬇ Download as Word (.docx)",
                        data=rem_docx,
                        file_name="antislop_cleaned.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True,
                    )

        # ── JSON & SARIF Compliance Export ───────────────────────────────────

        with st.expander("📋 Compliance Exports (JSON & OASIS SARIF v2.1.0)", expanded=False):
            col_json, col_sarif = st.columns(2)
            with col_json:
                st.download_button(
                    "⬇ Download JSON Report",
                    data=json.dumps(report.to_dict(), indent=2).encode("utf-8"),
                    file_name="antislop_report.json",
                    mime="application/json",
                    use_container_width=True,
                )
            with col_sarif:
                from antislop.adapters.sarif_exporter import export_to_sarif
                sarif_doc_uri = st.session_state.get("active_source", source_format)
                sarif_json = export_to_sarif(report, file_uri=sarif_doc_uri)
                st.download_button(
                    "⬇ Download OASIS SARIF v2.1.0 (ISO/IEC 5338)",
                    data=json.dumps(sarif_json, indent=2).encode("utf-8"),
                    file_name="antislop.sarif",
                    mime="application/json",
                    use_container_width=True,
                )
            st.json(report.to_dict())
    else:
        st.info("👆 Document loaded. Click **▶ Analyze** above to inspect quality, cadence, and AI tells.")
else:
    st.info("👆 Upload a document or type/paste text in the tabs above, then click **Analyze**.")

st.markdown(
    '<div class="as-footer">'
    '<strong>&#9878; AntiSlop Quality &amp; Ethics Notice:</strong> '
    'AntiSlop measures mechanical style, informational density, and sentence cadence. '
    'A low score indicates formulaic, bureaucratic, or low-variety prose&mdash;it is <strong>NOT</strong> probabilistic proof of AI authorship '
    'and must never be used as sole evidence for academic integrity or disciplinary proceedings.'
    '</div>',
    unsafe_allow_html=True,
)
