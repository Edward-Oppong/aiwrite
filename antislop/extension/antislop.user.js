// ==UserScript==
// @name         AntiSlop Real-Time Linter (Overleaf & Google Docs)
// @namespace    https://github.com/antislop/antislop
// @version      1.1.0
// @description  Instant AI writing quality audit and cadence inspector inside Overleaf, Google Docs, and web editors.
// @author       AntiSlop Contributors
// @match        https://www.overleaf.com/project/*
// @match        https://docs.google.com/document/*
// @grant        GM_xmlhttpRequest
// @connect      localhost
// @connect      127.0.0.1
// ==/UserScript==

(function () {
  'use strict';
  const API_ENDPOINT = "http://localhost:8000/api/v1/analyze";

  const pill = document.createElement("div");
  pill.id = "antislop-userscript-pill";
  pill.innerHTML = `
    <div style="position:fixed;bottom:20px;right:20px;z-index:9999999;font-family:-apple-system,sans-serif;background:#1e293b;color:#f8fafc;padding:7px 14px;border-radius:20px;box-shadow:0 8px 20px rgba(0,0,0,0.3);display:flex;align-items:center;gap:8px;font-size:12px;font-weight:600;cursor:pointer;border:1px solid #475569;">
      <span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#10b981;" id="as-dot"></span>
      <span id="as-label">AntiSlop: Click to Scan</span>
    </div>
  `;
  document.body.appendChild(pill);

  function scan() {
    let text = "";
    const ace = document.querySelector(".ace_editor");
    if (ace && window.ace) {
      try { text = window.ace.edit(ace).getValue(); } catch(e){}
    }
    if (!text) {
      const active = document.activeElement;
      if (active && (active.tagName === "TEXTAREA" || active.isContentEditable)) {
        text = active.value || active.innerText || "";
      }
    }
    if (!text || text.length < 30) return;

    GM_xmlhttpRequest({
      method: "POST",
      url: API_ENDPOINT,
      headers: { "Content-Type": "application/json" },
      data: JSON.stringify({ text: text.slice(0, 40000), profile: "academic" }),
      onload: function (res) {
        try {
          const data = JSON.parse(res.responseText);
          const lbl = document.getElementById("as-label");
          const dot = document.getElementById("as-dot");
          if (lbl && dot) {
            lbl.innerText = `AntiSlop: ${Math.round(data.score)}/100 (${data.status})`;
            dot.style.background = data.score >= 85 ? "#10b981" : (data.score >= 60 ? "#f59e0b" : "#ef4444");
          }
        } catch (e) {}
      },
      onerror: function () {
        const lbl = document.getElementById("as-label");
        if (lbl) lbl.innerText = "AntiSlop: Start server ('antislop serve')";
      }
    });
  }

  pill.addEventListener("click", scan);
  document.addEventListener("keyup", scan, { passive: true });
})();
