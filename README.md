<p align="center">
  <img src="docs/assets/antislop_hero.jpg" alt="AntiSlop — Forensic AI Text Quality & Humanization Framework" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3b82f6?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Tests-105_Passing-22c55e?style=for-the-badge&logo=pytest&logoColor=white" alt="105 Tests Passing" />
  <img src="https://img.shields.io/badge/Next.js-15_Studio-000000?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js 15" />
  <img src="https://img.shields.io/badge/Groq-Qwen_27B-f59e0b?style=for-the-badge" alt="Groq Cloud" />
  <img src="https://img.shields.io/badge/SARIF-v2.1.0-a855f7?style=for-the-badge" alt="SARIF v2.1.0" />
  <img src="https://img.shields.io/badge/License-MIT-10b981?style=for-the-badge" alt="MIT License" />
</p>

# 🛡️ AntiSlop: Unified Multimodal Anti-Slop & Quality Framework

An open-source, **deterministic, offline-first** quality framework designed to detect, sanitize, and humanize AI-generated text, academic manuscripts, technical documentation, and agent outputs.

> [!NOTE]
> **Ethics & Radical Transparency:** AntiSlop measures mechanical style, informational density, and sentence cadence — it is **not** a probabilistic "AI detector" and must never be used as sole evidence in academic integrity proceedings.

---

## 🔄 3-Step User Workflow

```mermaid
flowchart LR
    S1["1️⃣ Ingest Document<br/>PDF · DOCX · LaTeX · arXiv URL · Paste"] --> S2["2️⃣ Forensic Audit & Live Canvas<br/>Unicode · Clichés · WP:AISIGNS · Cadence"]
    S2 --> S3["3️⃣ Humanize & Export<br/>Groq / Deterministic · DOCX · TXT · SHA-256 Cert"]

    style S1 fill:#1e3a8a,stroke:#3b82f6,stroke-width:2px,color:#fafafa
    style S2 fill:#78350f,stroke:#f59e0b,stroke-width:2px,color:#fafafa
    style S3 fill:#064e3b,stroke:#22c55e,stroke-width:2px,color:#fafafa
```

---

## 🏗️ Architecture Overview

```mermaid
flowchart TD
    IN(["📄 Raw Input: Text, Markdown, PDF, DOCX, LaTeX, URL"]) --> ING["📥 Document Ingestion Adapter<br/>pymupdf4llm (PDF) · mammoth + unescaper (DOCX)"]
    ING --> L0["🔡 Layer 0: Unicode Hygiene<br/>Safe NFKC · ZWSP & Soft-Hyphen U+00AD Strip · i18n ZWJ/ZWNJ · Agent Delimiters"]
    L0 --> L1["🔤 Layer 1: Deterministic Rulesets & Context Guard<br/>GPTSlop · BerensLab · CWOnline · FeedHive · WP:AISIGNS · ESL Guard v1.2.0"]
    L1 --> L2["📉 Layer 2: Stylometrics & Calibrators<br/>Burstiness · Shannon Entropy · IMRaD Calibrator · Voiceprint Drift"]
    L2 --> FIX["⚡ Deterministic Deep Fix<br/>Throat-Clearing · Trailing Participles · False Dichotomies"]
    FIX --> PARA["🪄 Closed-Loop Paraphraser<br/>Groq Qwen 27B · Offline Synonyms · Local Ollama · Factual Anchor Lock"]
    PARA -->|Re-verify Score >= 85| OUT["🚀 Multi-Surface Outputs<br/>Streamlit UI · Next.js 15 Studio · LSP · GitHub Action · SARIF · DOCX"]

    style IN fill:#18181b,stroke:#52525b,color:#fafafa
    style ING fill:#1e293b,stroke:#38bdf8,color:#fafafa
    style L0 fill:#3b0764,stroke:#a855f7,color:#fafafa
    style L1 fill:#1e3a8a,stroke:#3b82f6,color:#fafafa
    style L2 fill:#7c2d12,stroke:#f97316,color:#fafafa
    style FIX fill:#78350f,stroke:#f59e0b,color:#fafafa
    style PARA fill:#065f46,stroke:#10b981,color:#fafafa
    style OUT fill:#052e16,stroke:#22c55e,stroke-width:2px,color:#fafafa
```

> [!TIP]
> **Zero Redundancy Guarantee:** `LexicalMatcher` deduplicates overlapping rule patterns at load time and resolves overlapping match spans at scan time (keeping the highest-severity, longest match).

---

## Key Capabilities

1. **100% Deterministic & Offline-First Core**  
   The core detection and repair layers run in **< 40 milliseconds** without calling external LLMs, incurring zero token costs, and ensuring sensitive documents never leave your machine.
2. **Markdown (`.md`), Code & LaTeX Formula Preservation**  
   Fenced code blocks (` ```...``` `), inline code (`` `...` ``), display and inline LaTeX math (`$p < 0.05$`, `$$\int ...$$`), and URLs are protected with reversible token masks (`__ANTISLOP_LOCKED_TOKEN_*__`). AntiSlop will never split semicolons or alter tokens inside technical Markdown blocks.
3. **Adversarial Homoglyph Normalization**  
   Detects and neutralizes mixed-script Cyrillic lookalikes (`а`, `е`, `о`, `р`, `с`, `х`) intentionally inserted into Latin words (e.g. `dеlvе`) to evade regex dictionaries (`HOMOGLYPH_EVASION_ATTEMPT`).
4. **Safe Internationalization (i18n) & Emoji Preservation**  
   Unlike naive zero-width strippers, AntiSlop respects Unicode grammar: it preserves Zero-Width Joiner (`U+200D`) sequences in multi-person emojis (`👨‍👩‍👧`) and Zero-Width Non-Joiner (`U+200C`) in Persian, Arabic, Urdu, and Indic scripts.
5. **DeepSeek Bilingual Punctuation Repair**  
   Detects and converts full-width punctuation (`：`, `，`, `。`, `（`, `）`) and ideographic spaces (`\u3000`) leaked into English text by Chinese bilingual tokenizers.
6. **Wikipedia `WP:AISIGNS` Integration**  
   Direct programmatic enforcement of Wikipedia's WikiProject AI Cleanup standards: flags empty significance flourishes in trailing present-participle clauses (*", highlighting a crucial milestone..."*), false dichotomies, and weasel attributions.
7. **Rhetorical & Linguistic Inspector**  
   Audits zombie nouns (nominalizations like *conduct an investigation* → *investigate*), passive voice overuse, and sentence opener monotony ruts.
8. **DOI & Academic Citation Sanity Resolver**  
   Verifies academic DOIs against the public Crossref API, extracts PubMed IDs and arXiv links, flags phantom citations, and accounts for bioRxiv/medRxiv/arXiv 24–72h preprint ingestion lag.
9. **Fact-Preserving Word Budget Pruner**  
   Intelligently trims bloated manuscripts to hit exact journal word budgets while strictly preserving empirical figures, percentages, p-values, formulas, and citations.
10. **Journal AI Disclosure Generator**  
    Generates publication-ready compliance declarations aligned with Nature, Elsevier, IEEE, ACM, and Taylor & Francis editorial guidelines.
11. **Hot-Reloadable Dynamic Genre Dictionaries with ReDoS Validation**  
    Dynamically loads and hot-reloads domain-calibrated word substitutions (`genre_synonyms.json`) while statically validating all user-entered patterns against catastrophic backtracking.
12. **Scanned / Raster PDF Warning**  
    Detects image-only scanned PDFs without embedded text layers and provides actionable guidance to apply OCR.
13. **Clean Multi-Format Export (Zero Markdown Leaks)**  
    Export remediated documents in three formats:
    - **Microsoft Word (`.docx`)**: Headings, bullets, and bolding render natively; all raw Markdown syntax (`[text](url)`, `![image](url)`, backslashes `\.`) is completely stripped.
    - **Clean Plain Text (`.txt`)**: 100% pure, natural prose with every Markdown tag, heading marker, asterisk, and link stripped.
    - **Clean Markdown (`.md`)**: Preserves technical code fences, inline backticks, and LaTeX formulas.
14. **World Englishes & Scientific Literal Protection (`esl_guard` v1.2.0)**  
    Protects legitimate regional idioms (Indian, Nigerian, Singaporean/Malaysian, and Hiberno-English) and literal scientific terms (*pivotal trial*, *robust regression*, *energy/fitness/loss landscape*) from false-positive AI slop penalties.
15. **Section-Aware IMRaD Calibrator, Voiceprint Profiler & BibTeX Auditor**  
    Deconstructs manuscripts into IMRaD sections with calibrated cadence tolerances, detects AI voice drift against an author's verified baseline, and audits `.bib` references against Crossref to catch hallucinated DOIs.
16. **Closed-Loop Output Verification, Live Interactive Canvas & Next.js Studio**  
    Click highlighted phrases inline in the **Live Interactive Canvas** or use the **3-Step Workflow** (**Ingest → Forensic Audit → Humanize & Export**). Also includes a Next.js 15 Live Studio in `web/` (`/`, `/imrad`, `/bib`).

---

## Installation

```bash
git clone https://github.com/Edward-Oppong/aiwrite.git
cd aiwrite
pip install -e .
```

To install optional document conversion dependencies (PDF & Word support):
```bash
pip install pymupdf4llm mammoth
```

---

## Usage

### 🚀 1. One-Click Full-Stack Launcher (Backend + Frontend Together)
Start both the **FastAPI REST API backend** (`http://localhost:8000`) and the **Streamlit web frontend** (`http://localhost:8501`) simultaneously with unified logging, automatic health checks, and graceful shutdown on `Ctrl+C`:

```bash
# Python runner (Windows, macOS, Linux)
python start.py

# Or Windows Batch / PowerShell shortcuts:
start.bat        # Double-click in Windows Explorer or run in CMD
.\start.ps1      # Run in PowerShell

# Or via the AntiSlop CLI:
antislop start
```

**Runner Flags:**
- `python start.py --no-browser` (starts both without auto-opening the browser)
- `python start.py --backend-port 8000 --frontend-port 8501` (custom ports)
- `python start.py --backend-only` (starts only the FastAPI microservice)
- `python start.py --frontend-only` (starts only the Streamlit dashboard)

---

### 2. Interactive Web Dashboard
Launch the frontend standalone:
```bash
streamlit run app.py
```
Open **`http://localhost:8501`** to:
- Drag-and-drop **PDF**, **DOCX**, **TXT**, or **Markdown** files.
- Inspect real-time **Burstiness**, **Lexical Entropy**, and **Slop Density**.
- View **Annotated Inline Highlights** with severity tooltips.
- Compare **Before / After Diff** when using Deep Fix.
- Reword text using the **Closed-Loop Paraphraser** (Deterministic or Local Ollama).
- Sync the latest community rulesets with one click.

---

## 📖 Feature Guide: How to Use AntiSlop

### 1. Document Ingestion & Exporting
- **Supported File Types:** PDF, Word (`.docx`), Markdown (`.md`), Plain Text (`.txt`), LaTeX (`.tex`), and Typst (`.typ`).
- **Semantic Preservation:** Headings, markdown tables, LaTeX math formulas (`$...$`), and citations are preserved during conversion.
- **Exporting Options:** 
  - **📄 Download Word (.docx)**: Produces a styled Word document with native headings, bullets, and bolding. All raw Markdown syntax, link URLs, and escape backslashes are automatically stripped.
  - **📝 Download Plain Text (.txt)**: Produces 100% pure, natural prose with all Markdown markup, `#` headings, `**` asterisks, and links stripped for clean email or portal pasting.
  - **📥 Download Markdown (.md)**: Exports clean Markdown with preserved code blocks and LaTeX equations.
  - **📜 Download Revision Certificate (.md)**: Produces an academic provenance certificate with cryptographic SHA-256 hashes for journal submission.

### 2. Calibrating Genre Profiles & Thresholds
Set the appropriate document profile in the sidebar to prevent false positives in specialized fields:
| Profile | Target Burstiness | Target Entropy | Key Exemptions |
|---|---|---|---|
| **`balanced`** | 6.0 | 0.65 | Standard general non-fiction rules |
| **`academic`** | 4.0 | 0.60 | Exempts formal transitions (*furthermore*, *moreover*) |
| **`technical-docs`** | 4.5 | 0.58 | Allows procedural lists and repetition |
| **`journalism`** | 8.0 | 0.70 | Enforces sharp, punchy sentence rhythm |
| **`creative-essay`** | 9.0 | 0.72 | Allows em-dashes and stylistic participles |
| **`narrative-nonfiction`** | 7.5 | 0.68 | Balances narrative pacing with lexical variety |
| **`legal-brief`** | 3.0 | 0.52 | Relaxes burstiness and weasel warnings for legal citations |

- **Burstiness Slider:** Standard deviation of sentence lengths. Low burstiness (< 4.0) indicates monotone AI pacing; high burstiness (> 6.0) indicates dynamic human rhythm.
- **Shannon Entropy Slider:** Vocabulary diversity. AI prose tends to cluster at low entropy (< 0.60).
- **Em-Dash Threshold:** Limits excessive em-dash usage (`—`), a common AI crutch.

### 3. Cadence & Sentence Rhythm Visualizer
- Visualizes every sentence length in chronological sequence as an interactive bar chart.
- Highlights **AI flatlines** where consecutive sentences hover around 16–22 words with zero rhythmic variation.
- Helps you identify where to break long compound sentences or add punchy fragments.

### 4. Word Budget, Construct Validity & Stylistic Reliability
- **Word Budget Pacing:** Set a target word count; AntiSlop tracks your progress with real-time word deltas and actionable trimming or expansion advice.
- **Construct Validity (Information Density Index):** Measures the proportion of content words (nouns, verbs, adjectives) versus grammatical glue. Low density (< 40%) flags hollow, filler-ridden writing.
- **Stylistic Reliability (Split-Half Section Consistency):** Analyzes vocabulary diversity and sentence-length stability between document halves to ensure your tone doesn't drift.

### 5. Deterministic Deep Fix (Instant Mechanical Cleanup)
- Runs in **< 10ms**, 100% offline at $0 cost.
- **What it fixes:**
  - Strips opening throat-clearing sentences (*"In today's fast-paced digital world..."*).
  - Prunes trailing present-participle flourishes (*", highlighting a critical milestone..."*).
  - Normalizes cliché conclusion headers (*"In conclusion, it is clear that..."*).
  - Collapses false dichotomies (*"It's not just about X; it's about Y"* → *"It is about Y"*).
- Review all mechanical edits in the **⚡ Before / After Diff** view before saving.

### 6. Closed-Loop Paraphraser & Reworder
Rewrite text without the risk of adding new AI slop:
- **Rewording Engines:**
  - **🚀 Groq Cloud (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`):** Ultra-fast diagnostic-guided paraphrasing with factual anchor locks and automatic `<think>` block cleanup. Set `GROQ_API_KEY` in `.env`.
  - **⚡ Deterministic Synonym Reworder:** Instant dictionary lookup on pre-sanitized text, 100% private, $0 token cost.
  - **🦙 Local Ollama:** Fully private local neural rewriting via `localhost:11434` (e.g. `llama3.2`, `mistral`).
  - **🔑 Custom API Gateway:** External cloud LLMs (OpenAI, Gemini, DeepSeek).
- **Pacing Strategies:**
  - **Balanced:** Maintains original document length while polishing vocabulary.
  - **Condense (~80% length):** Actively engages the Fact-Preserving Word Budget Pruner to trim ~18% of low-density filler sentences while strictly protecting all empirical data, numbers, p-values, citations, and formulas.
  - **Expand:** Substantive elaboration on high-density points.
  - **Readability & Cadence Polish:** Splits long compound sentences at transitional adverbs, softens punctuation, and injects sentence length variance to break robotic flatlines.
- **Factual Preservation Guard:** Verifies numbers, percentages, p-values, dates, and citations before delivering output. Any dropped or altered data triggers an immediate warning banner.

### 7. Academic Provenance & Revision Certificate
- Generates cryptographic SHA-256 digests of your original draft and revised manuscript.
- Adheres to **Elsevier, Springer Nature, and COPE** guidelines on ethical AI-assisted language polishing.
- Verifies that all underlying scientific findings and data remain the authentic work of the author.

### 8. Browser Extension (Overleaf & Google Docs)
- Audit manuscripts directly inside **Overleaf (LaTeX)** and **Google Docs**.
- **Install:** Load unpacked extension from `antislop/extension/` in `chrome://extensions/` and run `python -m uvicorn antislop.server:app --port 8000`.
- **Hotkey:** Highlight any paragraph and press **`Ctrl+Shift+S`** to scan in real time.

### 9. Custom Team Rules & Safe Feed Updates
- **Custom Rules:** Add proprietary team jargon or banned competitor mentions in the sidebar.
- **Safe Daily Sync:** Pull the latest community clichés with built-in **Core Vocabulary Quarantine** to prevent upstream supply-chain poisoning.

---

### 2. Git Pre-Commit Hook
Block AI slop or leaked prompt tokens from being committed to your repository.

Add to your `.pre-commit-config.yaml`:
```yaml
repos:
  - repo: local
    hooks:
      - id: antislop
        name: AntiSlop Quality Check
        entry: python -m antislop.pre_commit
        language: python
        types: [markdown, text]
```

Run directly from the terminal:
```bash
# Check staged files (blocks commit if score < 60 or delimiters leaked)
python antislop/pre_commit.py file1.md file2.txt

# Automatically remediate files in-place:
python antislop/pre_commit.py --fix file1.md
```

### 3. Command-Line Interface (CLI)
```bash
# Inspect a document
antislop -f my_document.md

# Auto-fix mechanical issues and write cleaned output
antislop -f my_document.md --fix -o cleaned.md

# Output structured JSON for automated CI/CD pipelines
antislop -f my_document.md --json

# Sync latest community rulesets from remote feeds
antislop --update
```

### 4. Python API
```python
from antislop import AntislopPipeline, AntislopConfig

pipeline = AntislopPipeline()

text = """
<think>Internal thought</think>
In today's fast-paced world, it's not just about speed; it's about agility.
Let's delve into this topic, highlighting a pivotal shift in software engineering.
"""

report = pipeline.analyze(text, auto_sanitize=True, deep_fix=True)

print(f"Status: {report.status} (Score: {report.score}/100)")
print(f"Cleaned Text:\n{report.remediated_text}")
for diag in report.diagnostics:
    print(f"[{diag.severity}] {diag.rule_id}: {diag.message}")
```

---

## Active Rulesets

Rulesets in `antislop/rulesets/` are automatically loaded and hot-reloaded:
* **`gptslop_core`**: Overused metaphors (*delve into*, *testament to*, *rich tapestry*, *beacon of hope*).
* **`sycophancy_hedging`**: Assistant greetings (*"Great question!"*, *"I'd be happy to help"*), hedges (*"has its merits"*), and customer service leaks (*"Feel free to"*).
* **`marketing_puffery`**: Jargon (*"world-class"*, *"industry-leading"*, *"synergy"*, *"move the needle"*, *"low-hanging fruit"*).
* **`deepseek_bilingual`**: Reasoning tags (`<think>`, `<|begin_of_thought|>`), full-width colons (`：`), commas (`，`), and ideographic spaces (`\u3000`).
* **`wp_aisigns`**: Wikipedia WikiProject AI Cleanup standards (trailing `-ing` participles, false dichotomies, weasel attributions).
* **`academic_peer_review_tells`**: Stanford/Nature 2024 scientific peer review markers (*commendable*, *burgeoning*, *complex interplay*, *realm of*).
* **`plain_language_guidelines`**: Statutory plain language compliance based on the Federal Plain Writing Act (*utilize* → *use*, *in order to* → *to*, *prior to* → *before*).
* **`chinese_llm_cliches`**: Chinese LLM formulaic patterns (*值得注意的是*, *是一把双刃剑*, *不可否认*).
* **`french_llm_cliches`**: French LLM hedging and clichés (*il est important de noter*, *mettre en lumière*, *force est de constater*).
* **`spanish_llm_cliches`**: Spanish LLM formulaic markers (*es importante destacar*, *cabe destacar*, *arrojar luz sobre*).
* **`esl_guard`**: Context guidelines and exemption rules preventing unfair penalties on non-native English writers.

---

## Streaming Interceptor (Real-time Token Filtering)

Sanitize streaming AI responses on the fly before tokens reach client UI or terminal:

```python
from antislop import StreamInterceptor

interceptor = StreamInterceptor(replace_slop=True)

# Wrap any string iterator (or an OpenAI / Anthropic stream generator)
for clean_chunk in interceptor.wrap(stream):
    print(clean_chunk, end="", flush=True)

# Convenience wrappers:
for chunk in interceptor.wrap_openai(openai_client_response): ...
for chunk in interceptor.wrap_anthropic(anthropic_stream_events): ...
```

---

## GitHub Actions & Shields.io Badge

AntiSlop includes a production-ready GitHub Actions workflow (`.github/workflows/antislop.yml`):
- Runs `antislop --sarif` and uploads directly to **GitHub Code Scanning & Security**.
- Posts automated quality reports as PR comments.
- Emits Shields.io-compatible badge endpoints (`antislop --badge antislop_badge.json`).

```bash
# Generate quality badge JSON locally
antislop -f README.md --badge ai-quality.json
```

---

## Running Tests

The test suite covers Unicode sanitization (including soft-hyphen `U+00AD` and homoglyphs), lexical matching, Wikipedia rules, stylometrics, diff rendering, pre-commit integration, closed-loop paraphrasing, multilingual & World Englishes protection, stream interception, rhetorical inspection, citation & BibTeX verification, IMRaD calibration, author voiceprint drift, LSP server, GitHub Action, budget pruning, ReDoS validation, clean multi-format export, and code block preservation (102 comprehensive unit tests):

```bash
python -m unittest discover -s tests -v
# Ran 102 tests in ~6.0s — OK
```

### Next.js Live Studio (`web/`)
```bash
cd web
npm install
npm run build
npm run dev   # http://localhost:3000 (connects to FastAPI on :8000)
```

---

## License

MIT
