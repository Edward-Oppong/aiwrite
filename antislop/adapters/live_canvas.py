"""
live_canvas.py — Interactive Hemingway / Grammarly-Style Live Editor Canvas
============================================================================
Generates a self-contained, zero-dependency HTML5/JS interactive rich-text
canvas for Streamlit (or standalone browser) where AI slop tells, clichés,
and Wikipedia editorial tells are highlighted inline with clickable popovers
for instant 1-click replacement, live score recalculation, and clipboard copy.
"""

from __future__ import annotations

import html
import json
from typing import Any, Dict, List

from antislop.core.types import Diagnostic, DiagnosticSeverity


def _extract_clean_suggestion(suggestion: str) -> str:
    if not suggestion:
        return ""
    cand = suggestion.split(",")[0].strip() if "," in suggestion else suggestion.strip()
    skip_prefixes = ("describe", "omit", "conclude", "state", "use ", "remove ", "avoid ", "replace ")
    if any(cand.lower().startswith(p) for p in skip_prefixes):
        return ""
    return cand


def render_live_canvas_html(
    text: str,
    diagnostics: List[Diagnostic],
    initial_score: float = 100.0,
) -> str:
    """
    Renders an interactive HTML5/JS editor canvas with inline clickable highlights,
    1-click phrase replacement popovers, live score updates, and copy-to-clipboard.
    """
    # Build serializable diagnostic items with exact match text and clean replacement
    items: List[Dict[str, Any]] = []
    seen_spans = set()
    for idx, d in enumerate(diagnostics):
        if not d.match_text or not d.match_text.strip():
            continue
        m_txt = d.match_text
        if m_txt in seen_spans:
            continue
        seen_spans.add(m_txt)
        clean_rep = _extract_clean_suggestion(d.suggestion or "")
        items.append({
            "id": idx,
            "rule_id": d.rule_id,
            "layer": d.layer,
            "severity": d.severity.value,
            "message": d.message,
            "match_text": m_txt,
            "suggestion": d.suggestion or "",
            "replacement": clean_rep,
        })

    payload_json = json.dumps({
        "text": text,
        "items": items,
        "initialScore": round(initial_score, 1),
    }).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
  :root {{
    --bg: #09090b;
    --surface: #18181b;
    --elevated: #27272a;
    --border: #3f3f46;
    --text: #fafafa;
    --muted: #a1a1aa;
    --accent: #3b82f6;
    --success: #22c55e;
    --warning: #f59e0b;
    --danger: #ef4444;
    --critical: #a855f7;
  }}
  * {{ box-sizing: border-box; font-family: 'Outfit', system-ui, sans-serif; }}
  body {{
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: var(--text);
  }}
  .canvas-shell {{
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
    overflow: hidden;
    display: flex;
    flex-direction: column;
    height: 460px;
  }}
  .toolbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    background: var(--elevated);
    border-bottom: 1px solid var(--border);
    gap: 10px;
    flex-wrap: wrap;
  }}
  .stats {{
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 0.82rem;
    color: var(--muted);
  }}
  .pill {{
    padding: 3px 10px;
    border-radius: 999px;
    font-weight: 600;
    font-size: 0.78rem;
  }}
  .pill-score-pass {{ background: rgba(34,197,94,0.16); color: var(--success); border: 1px solid rgba(34,197,94,0.35); }}
  .pill-score-flag {{ background: rgba(245,158,11,0.16); color: var(--warning); border: 1px solid rgba(245,158,11,0.35); }}
  .pill-score-reject {{ background: rgba(239,68,68,0.16); color: var(--danger); border: 1px solid rgba(239,68,68,0.35); }}
  .actions {{
    display: flex;
    gap: 8px;
  }}
  .btn {{
    background: var(--accent);
    color: white;
    border: none;
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 0.78rem;
    font-weight: 600;
    cursor: pointer;
    transition: opacity 0.15s;
  }}
  .btn:hover {{ opacity: 0.9; }}
  .btn-secondary {{
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border);
  }}
  .editor-area {{
    padding: 18px 20px;
    overflow-y: auto;
    flex: 1;
    line-height: 1.75;
    font-size: 0.94rem;
    white-space: pre-wrap;
    position: relative;
  }}
  .hl {{
    border-radius: 4px;
    padding: 1px 4px;
    cursor: pointer;
    font-weight: 500;
    transition: filter 0.12s;
  }}
  .hl:hover {{ filter: brightness(1.25); }}
  .hl-CRITICAL {{ background: rgba(168,85,247,0.25); border-bottom: 2px solid var(--critical); color: #f3e8ff; }}
  .hl-HIGH     {{ background: rgba(239,68,68,0.24); border-bottom: 2px solid var(--danger); color: #fee2e2; }}
  .hl-MEDIUM   {{ background: rgba(245,158,11,0.22); border-bottom: 2px solid var(--warning); color: #fef3c7; }}
  .hl-LOW, .hl-INFO {{ background: rgba(59,130,246,0.22); border-bottom: 2px solid var(--accent); color: #dbeafe; }}

  .popover {{
    position: fixed;
    z-index: 9999;
    background: #111114;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 14px;
    width: 310px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.65);
    display: none;
  }}
  .pop-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 6px;
  }}
  .pop-rule {{ font-size: 0.75rem; font-weight: 700; font-family: 'JetBrains Mono', monospace; color: var(--accent); }}
  .pop-sev {{ font-size: 0.68rem; font-weight: 700; padding: 1px 6px; border-radius: 4px; background: var(--elevated); }}
  .pop-msg {{ font-size: 0.8rem; color: var(--muted); margin-bottom: 10px; line-height: 1.4; }}
  .pop-actions {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .toast {{
    font-size: 0.76rem;
    color: var(--success);
    font-weight: 600;
    display: none;
  }}
</style>
</head>
<body>
<div class="canvas-shell">
  <div class="toolbar">
    <div class="stats">
      <span id="scorePill" class="pill pill-score-pass">Score: {initial_score:.0f}/100</span>
      <span id="issueCount">0 active tells</span>
      <span id="wordCount">0 words</span>
      <span id="toastMsg" class="toast">✓ Copied!</span>
    </div>
    <div class="actions">
      <button class="btn" onclick="applyAllFixes()">⚡ Fix All Suggestions</button>
      <button class="btn btn-secondary" onclick="copyCleanText()">📋 Copy Clean Text</button>
    </div>
  </div>
  <div id="editor" class="editor-area"></div>
</div>

<div id="popover" class="popover">
  <div class="pop-head">
    <span id="popRule" class="pop-rule"></span>
    <span id="popSev" class="pop-sev"></span>
  </div>
  <div id="popMsg" class="pop-msg"></div>
  <div id="popActions" class="pop-actions"></div>
</div>

<script>
const STATE = {payload_json};
let currentText = STATE.text;
let activeItems = [...STATE.items];
let currentScore = STATE.initialScore;
const SEV_WEIGHTS = {{ CRITICAL: 25, HIGH: 15, MEDIUM: 8, LOW: 3, INFO: 0 }};

function escapeHtml(str) {{
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}}

function render() {{
  const editor = document.getElementById("editor");
  // Tokenize occurrences of remaining activeItems
  let spans = [];
  for (const item of activeItems) {{
    const idx = currentText.indexOf(item.match_text);
    if (idx !== -1) {{
      spans.push({{ start: idx, end: idx + item.match_text.length, item }});
    }}
  }}
  spans.sort((a, b) => a.start - b.start);

  // Deduplicate overlapping spans
  const nonOverlap = [];
  let lastEnd = 0;
  for (const s of spans) {{
    if (s.start >= lastEnd) {{
      nonOverlap.push(s);
      lastEnd = s.end;
    }}
  }}

  let htmlOut = "";
  let cursor = 0;
  for (const s of nonOverlap) {{
    htmlOut += escapeHtml(currentText.slice(cursor, s.start));
    const cls = "hl hl-" + s.item.severity;
    htmlOut += `<span class="${{cls}}" onclick="openPopover(event, ${{s.item.id}})">${{escapeHtml(s.item.match_text)}}</span>`;
    cursor = s.end;
  }}
  htmlOut += escapeHtml(currentText.slice(cursor));
  editor.innerHTML = htmlOut;

  // Update toolbar metrics
  const words = (currentText.match(/\\b\\w+\\b/g) || []).length;
  document.getElementById("wordCount").textContent = words.toLocaleString() + " words";
  document.getElementById("issueCount").textContent = nonOverlap.length + " active tell(s)";

  const pill = document.getElementById("scorePill");
  const clamped = Math.max(0, Math.min(100, Math.round(currentScore)));
  pill.textContent = "Score: " + clamped + "/100";
  pill.className = "pill " + (clamped >= 85 ? "pill-score-pass" : (clamped >= 60 ? "pill-score-flag" : "pill-score-reject"));
}}

function openPopover(evt, itemId) {{
  evt.stopPropagation();
  const item = activeItems.find(x => x.id === itemId);
  if (!item) return;

  const pop = document.getElementById("popover");
  document.getElementById("popRule").textContent = item.rule_id;
  document.getElementById("popSev").textContent = item.severity;
  document.getElementById("popMsg").textContent = item.message + (item.suggestion ? " — Tip: " + item.suggestion : "");

  const actions = document.getElementById("popActions");
  actions.innerHTML = "";
  if (item.replacement) {{
    const btnRep = document.createElement("button");
    btnRep.className = "btn";
    btnRep.textContent = "Replace → '" + item.replacement + "'";
    btnRep.onclick = () => replaceItem(item.id, item.replacement);
    actions.appendChild(btnRep);
  }}
  const btnDismiss = document.createElement("button");
  btnDismiss.className = "btn btn-secondary";
  btnDismiss.textContent = "Ignore";
  btnDismiss.onclick = () => dismissItem(item.id);
  actions.appendChild(btnDismiss);

  const rect = evt.target.getBoundingClientRect();
  pop.style.left = Math.min(window.innerWidth - 330, Math.max(10, rect.left)) + "px";
  pop.style.top = Math.min(window.innerHeight - 160, rect.bottom + 8) + "px";
  pop.style.display = "block";
}}

function replaceItem(itemId, rep) {{
  const item = activeItems.find(x => x.id === itemId);
  if (!item) return;
  currentText = currentText.replace(item.match_text, rep);
  currentScore = Math.min(100, currentScore + (SEV_WEIGHTS[item.severity] || 5));
  activeItems = activeItems.filter(x => x.id !== itemId);
  closePopover();
  render();
}}

function dismissItem(itemId) {{
  activeItems = activeItems.filter(x => x.id !== itemId);
  closePopover();
  render();
}}

function applyAllFixes() {{
  let changed = false;
  for (const item of [...activeItems]) {{
    if (item.replacement && currentText.includes(item.match_text)) {{
      currentText = currentText.replace(item.match_text, item.replacement);
      currentScore = Math.min(100, currentScore + (SEV_WEIGHTS[item.severity] || 5));
      activeItems = activeItems.filter(x => x.id !== item.id);
      changed = true;
    }}
  }}
  if (changed) {{
    closePopover();
    render();
  }}
}}

function copyCleanText() {{
  navigator.clipboard.writeText(currentText).then(() => {{
    const t = document.getElementById("toastMsg");
    t.style.display = "inline";
    setTimeout(() => {{ t.style.display = "none"; }}, 2000);
  }});
}}

function closePopover() {{
  document.getElementById("popover").style.display = "none";
}}

document.addEventListener("click", closePopover);
render();
</script>
</body>
</html>"""
