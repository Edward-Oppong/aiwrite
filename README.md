# AntiSlop: Unified Multimodal Anti-Slop Framework

An open-source quality and anti-slop framework designed to detect, sanitize, and de-slop AI-generated text, documentation, code, and agent outputs.

---

## Architecture & Layers

```
Raw Input (Text, Markdown, PDF, DOCX)
   │
   ▼
[Document Ingestion Adapter]
   ├── PDF → Markdown (via pymupdf4llm, preserving tables & layout)
   └── DOCX → Markdown (via mammoth, semantic heading preservation)
   │
   ▼
[Layer 0: Unicode Hygiene & Ingestion]
   ├── Safe NFKC Normalization
   ├── Zero-Width Token Stripper (ZWSP, BOM, Word Joiners)
   ├── i18n & Emoji Preservation (keeps ZWJ for emojis & ZWNJ for Arabic/Indic)
   ├── Agent Delimiter Purge (OpenAI, Claude, Gemini, DeepSeek)
   └── Full-Width Punctuation Converter (DeepSeek bilingual leaks)
   │
   ▼
[Layer 1: Deterministic Rules & Patterns]
   ├── Lexical Clichés & GPTisms (AlpinDale/gptslop dataset)
   ├── Sycophancy & Hedging Engine (Assistant persona leaks, both-sides platitudes)
   ├── Marketing Puffery & Corporate Jargon (Superlatives, hype idioms)
   ├── DeepSeek & Bilingual Anomaly Detector (Reasoning tokens, full-width leaks)
   ├── Wikipedia WP:AISIGNS Pattern Engine (Trailing participles, puffery, weasels)
   └── Punctuation Metrics (Em-dash density throttling)
   │
   ▼
[Layer 2: Stylometrics & Entropy Engine]
   ├── Burstiness Index (Sentence-length StdDev)
   ├── Lexical Entropy (Normalized Shannon entropy & Type-Token Ratio)
   └── Slop Density Metric
   │
   ▼
[Deterministic Auto-Fix Engine]
   ├── Strips throat-clearing openers
   ├── Trims trailing present-participle clauses
   ├── Normalizes formulaic conclusions & excess whitespace
   └── Collapses false dichotomies ("It's not just about X, it's about Y")
   │
   ▼
[Reporting & Visualization]
   ├── Web UI with Inline Highlighting (<mark> severity tags) & Before/After Diff
   ├── Git Pre-Commit Hook Integration (.pre-commit-hooks.yaml)
   └── JSON / SARIF Diagnostics for CI/CD Pipelines
```

---

## Installation

```bash
git clone https://github.com/your-org/antislop.git
cd antislop
pip install -e .
```

---

## Usage

### 1. Interactive Web UI
Launch the interactive Streamlit dashboard:
```bash
streamlit run app.py
```
Open **`http://localhost:8501`** in your browser to:
- Drop in **PDF**, **DOCX**, **TXT**, or **Markdown** files.
- Inspect real-time **Burstiness**, **Lexical Entropy**, and **Slop Density**.
- View **Annotated Inline Highlights** with severity tooltips.
- Compare **Before / After Diff** when using Deep Fix.
- Export full JSON reports.

### 2. Git Pre-Commit Hook (CI/CD)
Block AI-generated slop or leaked prompt tokens from entering your repository automatically.

Add to your `.pre-commit-config.yaml`:
```yaml
repos:
  - repo: local
    hooks:
      - id: antislop
        name: AntiSlop Check
        entry: python -m antislop.pre_commit
        language: python
        types: [markdown, text]
```

Or run directly from the command line:
```bash
python antislop/pre_commit.py file1.md file2.txt
# Auto-fix in-place:
python antislop/pre_commit.py --fix file1.md
```

### 3. CLI
```bash
# Check a document
antislop -f my_document.md

# Auto-fix and write cleaned output
antislop -f my_document.md --fix -o cleaned.md

# Output JSON for automated pipelines
antislop -f my_document.md --json
```

---

## Active Rulesets

All rulesets in `antislop/rulesets/` are auto-discovered dynamically:
* **`gptslop_core`**: Overused LLM metaphors (*delve into*, *testament to*, *rich tapestry*, *beacon of hope*).
* **`sycophancy_hedging`**: Assistant greetings (*"Great question!"*, *"I'd be happy to help"*), hedges (*"has its merits"*), and customer service leaks (*"Feel free to"*).
* **`marketing_puffery`**: Jargon (*"world-class"*, *"industry-leading"*, *"synergy"*, *"move the needle"*, *"low-hanging fruit"*).
* **`deepseek_bilingual`**: Reasoning tags (`<think>`, `<|begin_of_thought|>`), full-width colons (`：`), full-width commas (`，`), and ideographic spaces (`\u3000`).
* **`wp_aisigns`**: Wikipedia WikiProject AI Cleanup standards (trailing `-ing` participles, false dichotomies, weasel attributions).
* **`esl_guard`**: Context guidelines and exemption rules preventing unfair penalties on non-native English writers.

---

## Running Tests

```bash
python -m unittest tests/test_antislop.py -v
```

---

## License

MIT
