// AntiSlop Browser Content Script — Injects live quality pill into Overleaf and web editors
(function () {
  if (window.__antislop_injected) return;
  window.__antislop_injected = true;

  const API_ENDPOINT = "http://localhost:8000/api/v1/analyze";

  // Create floating pill container
  const pill = document.createElement("div");
  pill.id = "antislop-floating-pill";
  pill.innerHTML = `
    <div style="position:fixed;bottom:24px;right:24px;z-index:999999;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;background:#111827;color:#f9fafb;padding:8px 16px;border-radius:24px;box-shadow:0 10px 25px -5px rgba(0,0,0,0.3);display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;cursor:pointer;border:1px solid #374151;transition:all 0.2s ease;">
      <span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#10b981;" id="antislop-dot"></span>
      <span id="antislop-label">AntiSlop: Ready</span>
    </div>
  `;
  document.body.appendChild(pill);

  let lastScan = 0;
  async function scanEditor() {
    const now = Date.now();
    if (now - lastScan < 2000) return; // Debounce 2s
    lastScan = now;

    // Extract text from Overleaf or generic active textarea/contenteditable
    let text = "";
    const aceEditor = document.querySelector(".ace_editor");
    if (aceEditor && window.ace) {
      try { text = window.ace.edit(aceEditor).getValue(); } catch(e){}
    }
    if (!text) {
      const activeEl = document.activeElement;
      if (activeEl && (activeEl.tagName === "TEXTAREA" || activeEl.isContentEditable)) {
        text = activeEl.value || activeEl.innerText || "";
      }
    }
    if (!text || text.length < 50) return;

    try {
      const res = await fetch(API_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text.slice(0, 30000), profile: "academic" })
      });
      if (!res.ok) return;
      const data = await res.json();
      
      const label = document.getElementById("antislop-label");
      const dot = document.getElementById("antislop-dot");
      if (label && dot) {
        label.innerText = `AntiSlop: ${Math.round(data.score)}/100 (${data.status})`;
        dot.style.background = data.score >= 85 ? "#10b981" : (data.score >= 60 ? "#f59e0b" : "#ef4444");
      }
    } catch (e) {
      // Local server not running — show graceful offline indicator
      const label = document.getElementById("antislop-label");
      if (label) label.innerText = "AntiSlop: Offline (run 'antislop serve')";
    }
  }

  // Trigger on typing or clicking inside editor
  document.addEventListener("keyup", scanEditor, { passive: true });
  pill.addEventListener("click", scanEditor);
})();
