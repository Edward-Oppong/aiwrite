# AntiSlop Browser Extension & Userscript (Overleaf + Google Docs)

Zero-friction, real-time writing hygiene and sentence cadence linter directly embedded in your writing workflows.

## Features
- **Overleaf & Google Docs Integration:** Floating inspection badge in the bottom-right corner of your editor.
- **Selection Audit:** Select any paragraph in Overleaf or Google Docs and click **"Audit Selection"** (or press `Ctrl+Shift+S`) to lint via the local AntiSlop REST microservice (`http://localhost:8000/scan`).
- **Zero Cloud Leakage:** All requests go to your private offline microservice. No proprietary text is sent to third-party cloud servers.
- **Instant Fix Extraction:** Copy remediated text and download editorial certificates with one click.

---

## Installation Options

### Option A: Chrome / Edge / Brave (Unpacked Extension)
1. Open your browser and navigate to `chrome://extensions/` (or `edge://extensions/`).
2. Toggle on **"Developer mode"** in the top right.
3. Click **"Load unpacked"**.
4. Select this directory (`antislop/extension`).
5. Ensure the AntiSlop REST microservice is running:
   ```bash
   python -m uvicorn antislop.server:app --port 8000
   ```
6. Open any Overleaf project or Google Doc; the floating badge `🛡️ AntiSlop` will appear in the bottom-right corner.

### Option B: Tampermonkey / Violentmonkey (Zero-Install Userscript)
1. Install [Tampermonkey](https://www.tampermonkey.net/) or [Violentmonkey](https://violentmonkey.github.io/) in your browser.
2. Create a new script and paste the contents of [`antislop.user.js`](./antislop.user.js).
3. Save the script and reload Overleaf or Google Docs.
