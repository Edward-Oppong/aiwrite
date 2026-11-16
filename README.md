# AntiSlop: Unified Multimodal Anti-Slop & Quality Framework

An open-source, deterministic, offline-first quality framework designed to detect, sanitize, and de-slop AI-generated text, technical documentation, code, and agent outputs.

---

## Architecture Overview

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
   └── Full-Width Punctuation Converter (DeepSeek bilingual leaks: ：，。)
   │
   ▼
[Layer 1: Deterministic Rules & Pattern Matchers]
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
   └── Slop Density Metric (Violations per 100 words)
   │
   ▼
[Deterministic Auto-Fix Engine]
   ├── Strips throat-clearing opening sentences
   ├── Trims trailing present-participle summary clauses
   ├── Normalizes formulaic conclusion markers & whitespace
   └── Collapses false dichotomies ("It's not just about X, it's about Y")
   │
   ▼
[Closed-Loop Paraphraser & Reworder]
   ├── Tier 1: Deterministic synonym rewording (0ms, offline, zero-AI)
   ├── Tier 2: Semantic paraphrasing via Local Ollama or API
   └── AUTOMATIC VERIFICATION: Candidate rewrites are re-ingested into AntiSlop
       to guarantee zero residual slop before delivery
   │
   ▼
[Reporting & Visualization]
   ├── Interactive Streamlit Web UI (Annotated <mark> highlights & visual diff)
   ├── Git Pre-Commit Hook Integration (.pre-commit-hooks.yaml)
   └── JSON / SARIF Diagnostics for CI/CD Pipelines
```

---

## Key Capabilities

1. **100% Deterministic & Offline-First Core**  
   The core detection and repair layers run in **< 40 milliseconds** without calling external LLMs, incurring zero token costs, and ensuring sensitive documents never leave your machine.
2. **Safe Internationalization (i18n) & Emoji Preservation**  
   Unlike naive zero-width strippers, AntiSlop respects Unicode grammar: it preserves Zero-Width Joiner (`U+200D`) sequences in multi-person emojis (`👨‍👩‍👧`) and Zero-Width Non-Joiner (`U+200C`) in Persian, Arabic, Urdu, and Indic scripts.
3. **DeepSeek Bilingual Punctuation Repair**  
   Detects and converts full-width punctuation (`：`, `，`, `。`, `（`, `）`) and ideographic spaces (`\u3000`) leaked into English text by Chinese bilingual tokenizers.
4. **Wikipedia `WP:AISIGNS` Integration**  
   Direct programmatic enforcement of Wikipedia's WikiProject AI Cleanup standards: flags empty significance flourishes in trailing present-participle clauses (*", highlighting a crucial milestone..."*), false dichotomies, and weasel attributions.
5. **Closed-Loop Output Verification**  
   When using AI to reword text, the output is automatically piped back through AntiSlop to verify that the score improved and no new model tells were introduced.
6. **Dynamic Daily Ruleset Sync**  
   Connects to remote community feeds to keep cliché dictionaries up to date with 24-hour rate-limiting and graceful offline fallback.

---

## Installation

```bash
git clone https://github.com/your-org/antislop.git
cd antislop
pip install -e .
```

To install optional document conversion dependencies (PDF & Word support):
```bash
pip install pymupdf4llm mammoth
```

---

## Usage

### 1. Interactive Web Dashboard
Launch the local web UI:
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

The test suite covers Unicode sanitization, lexical matching, Wikipedia rules, stylometrics, diff rendering, pre-commit integration, closed-loop paraphrasing, multilingual detection, and stream interception (37 tests):

```bash
python -m unittest discover -s tests -v
```

---

## License

MIT
