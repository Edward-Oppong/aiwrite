from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="antislop",
        description="Unified Multimodal Anti-Slop Framework: Detecting AI cliches, Wikipedia tells, and Unicode artifacts.",
    )
    parser.add_argument("input", nargs="?", help="Text string, file path, or '-' for stdin")
    parser.add_argument("-f", "--file", help="Path to input text or markdown file")
    parser.add_argument("--fix", action="store_true", help="Auto-fix deterministic Unicode, punctuation, and delimiter issues")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format")
    parser.add_argument("--sarif", action="store_true", help="Output results in OASIS SARIF v2.1.0 format (ISO/IEC 5338 standard for CI/CD & GitHub Security)")
    parser.add_argument("-o", "--output", help="Write cleaned output or scan report to file")
    parser.add_argument("-c", "--config", help="Path to custom antislop.json configuration")
    parser.add_argument("--profile", choices=["academic", "technical-docs", "journalism", "balanced"], help="Select genre profile preset")
    parser.add_argument("--scan", help="Scan an entire directory recursively for repository-level health")
    parser.add_argument("--badge", help="Generate a Shields.io compatible JSON badge endpoint (e.g. --badge antislop-badge.json)")
    parser.add_argument("--export-vale", help="Export AntiSlop rules as a native Vale style package (.vale/styles/AntiSlop)")
    parser.add_argument("--export-vscode", action="store_true", help="Generate .vscode/settings.json and tasks for real-time editor diagnostics")
    parser.add_argument("--update", action="store_true", help="Sync latest community rulesets and AI slop patterns from remote feeds")
    parser.add_argument("--url", help="Dynamically ingest directly from an arXiv ID/URL or web page URL")
    parser.add_argument("--mine-slop", action="store_true", help="Extract emerging AI slop patterns from text using Groq LLM extraction")
    parser.add_argument("--save-mined", action="store_true", help="Automatically save mined slop candidates to local custom ruleset")
    parser.add_argument("--start", action="store_true", help="Start both the REST API backend and the Streamlit frontend together")
    parser.add_argument("--serve", action="store_true", help="Start the headless REST API microservice (FastAPI + OpenAPI docs)")
    parser.add_argument("--port", type=int, default=8000, help="Port for REST API server (default: 8000)")
    parser.add_argument("--host", default="0.0.0.0", help="Host interface for REST API server (default: 0.0.0.0)")
    parser.add_argument("--lsp", action="store_true", help="Start Language Server Protocol (LSP) daemon for VS Code/Neovim/Cursor")
    parser.add_argument("--ci", "--github-action", dest="ci", action="store_true", help="Run GitHub Actions / CI audit runner")
    parser.add_argument("--fail-under", type=float, default=75.0, help="Minimum score threshold for CI quality gate (default: 75.0)")
    parser.add_argument("--bib", help="Audit a BibTeX (.bib) file for hallucinated/phantom references")
    parser.add_argument("--imrad", action="store_true", help="Perform section-aware IMRaD manuscript calibration")
    parser.add_argument("--voiceprint-samples", nargs="+", help="One or more human writing sample files to build author voiceprint")
    parser.add_argument("--check-drift", help="Compare input document against author voiceprint JSON file")

    args = parser.parse_args()

    # Handle Language Server Protocol (LSP) Daemon
    if args.lsp or (args.input == "lsp"):
        from antislop.adapters.lsp_server import main as lsp_main
        lsp_main()
        return 0

    # Handle CI / GitHub Action runner
    if args.ci or (args.input == "ci"):
        from antislop.adapters.github_action import run_github_action_audit
        target_path = Path(args.file or args.input or ".")
        files = [target_path] if target_path.is_file() else list(target_path.rglob("*.md")) + list(target_path.rglob("*.tex"))
        return run_github_action_audit(files, fail_under=args.fail_under)

    # Handle BibTeX Audit
    if args.bib:
        from antislop.adapters.bibtex_auditor import audit_bibtex
        bib_file = Path(args.bib)
        if not bib_file.exists():
            print(f"Error: BibTeX file not found: {args.bib}")
            return 1
        print(f"\nAuditing BibTeX references in {args.bib} against Crossref registry...")
        report = audit_bibtex(bib_file.read_text(encoding="utf-8", errors="replace"), check_online=True)
        print(f"\n{'='*65}\n  BibTeX Audit Status: {report.status}\n{'='*65}")
        print(f"  • Total References: {report.total_entries}")
        print(f"  • Verified Authentic: {report.verified_count}")
        print(f"  • Suspicious / Hallucinated: {report.suspicious_count}\n")
        for e in report.entries:
            tag = "✅ VERIFIED" if e.is_verified else "⚠️ SUSPICIOUS"
            print(f"  [{tag}] @{e.entry_type}{{{e.cite_key}}}: \"{e.title[:65]}\"")
            if e.error_message:
                print(f"          Reason: {e.error_message}")
        print(f"\n{report.summary}\n{'='*65}\n")
        return 0

    # Handle Voiceprint Creation
    if args.voiceprint_samples:
        from antislop.layers.voiceprint import build_voiceprint
        sample_texts = [Path(p).read_text(encoding="utf-8", errors="replace") for p in args.voiceprint_samples if Path(p).exists()]
        vp = build_voiceprint(sample_texts, author_name="Author")
        out_json = json.dumps(vp.to_dict(), indent=2)
        if args.output:
            Path(args.output).write_text(out_json, encoding="utf-8")
            print(f"Author voiceprint profile written to: {args.output}")
        else:
            print("\n" + out_json)
        return 0

    # Handle Full-Stack Start (Backend + Frontend)
    if getattr(args, "start", False) or (args.input == "start"):
        start_script = Path(__file__).resolve().parent.parent / "start.py"
        import subprocess
        return subprocess.run([sys.executable, str(start_script)] + sys.argv[2:]).returncode

    # Handle Headless REST API server
    if args.serve or (args.input == "serve"):
        from antislop.server import start_server
        start_server(host=args.host, port=args.port)
        return 0

    # Handle Vale style export
    if args.export_vale:
        from antislop.adapters.vale_exporter import ValeExporter
        exporter = ValeExporter()
        out_dir = exporter.export(args.export_vale)
        print(f"\n✓ Exported native Vale style package to: {out_dir}")
        print(f"✓ Created sample .vale.ini at: {Path(args.export_vale) / '.vale.ini'}\n")
        return 0

    # Handle VS Code configuration export
    if args.export_vscode:
        from antislop.adapters.vscode_generator import generate_vscode_config
        target = generate_vscode_config(".")
        print(f"\n✓ Generated VS Code / Cursor workspace configurations in: {target}")
        print(f"✓ Configured tasks: 'AntiSlop: Scan Current File' & 'AntiSlop: Auto-Fix Current File'\n")
        return 0

    # Load configuration
    if args.config:
        config = AntislopConfig.load_file(args.config)
    else:
        config = AntislopConfig()

    if args.profile:
        config.profile = args.profile

    pipeline = AntislopPipeline(config)

    # Handle directory batch scan
    if args.scan:
        from antislop.adapters.batch_scanner import BatchScanner
        scanner = BatchScanner(config)
        print(f"\nScanning directory: {args.scan} ...")
        batch_report = scanner.scan_directory(args.scan)
        print(batch_report.to_markdown())

        if args.output:
            Path(args.output).write_text(batch_report.to_markdown(), encoding="utf-8")
            print(f"Report written to {args.output}")

        if args.badge:
            score = int(round(batch_report.average_score))
            color = "brightgreen" if score >= 85 else ("yellow" if score >= 60 else "red")
            badge_data = {
                "schemaVersion": 1,
                "label": "AI Quality",
                "message": f"{score}/100",
                "color": color,
            }
            Path(args.badge).write_text(json.dumps(badge_data, indent=2), encoding="utf-8")
            print(f"✓ Shields.io badge JSON written to: {args.badge}")

        return 0 if batch_report.average_score >= 60 else 1

    # Handle explicit ruleset update
    if args.update:
        print("\n=== AntiSlop Ruleset Sync ===")
        logs = pipeline.update_rulesets()
        for log_entry in logs:
            print(f"  {log_entry}")
        print(f"Sync complete. Active rules: {len(pipeline.lexical_layer.rules)}\n")
        if not (args.file or args.input):
            return 0

    # Determine input text
    text = ""
    file_path = args.file or (args.input if args.input and Path(args.input).exists() else None)

    if args.url:
        from antislop.adapters.document_converter import fetch_url_to_markdown
        print(f"\n🌐 Fetching dynamic content from: {args.url} ...")
        text, detected_type = fetch_url_to_markdown(args.url)
        print(f"✓ Ingested {len(text.split())} words as {detected_type}\n")
    elif file_path:
        p = Path(file_path)
        if not p.is_file():
            print(f"Error: File not found: {file_path}", file=sys.stderr)
            return 1
        text = p.read_text(encoding="utf-8")
    elif args.input == "-" or not sys.stdin.isatty():
        text = sys.stdin.read()
    elif args.input:
        text = args.input
    else:
        parser.print_help()
        return 1

    # Handle Dynamic Slop Mining via Groq
    if args.mine_slop:
        from antislop.adapters.slop_miner import DynamicSlopMiner
        miner = DynamicSlopMiner(pipeline)
        print("\n🔬 Mining text for emerging AI slop patterns via Groq LLM...")
        try:
            candidates = miner.mine_text(text)
            print(f"\nFound {len(candidates)} candidate AI slop tell(s):\n")
            for i, c in enumerate(candidates, 1):
                print(f"  {i}. \"{c.phrase}\" ({c.category.upper()}) — {c.occurrences} occurrence(s)")
                print(f"     Explanation: {c.explanation}")
                if c.suggestion:
                    print(f"     Suggestion:  \"{c.suggestion}\"")
                print(f"     Pattern:     {c.pattern}\n")

            if args.save_mined and candidates:
                total_rules = miner.save_candidates(candidates)
                print(f"✓ Successfully saved {len(candidates)} candidate(s) to custom_mined_rules.json (Total rules: {total_rules})\n")
        except Exception as e:
            print(f"Slop mining error: {e}", file=sys.stderr)
        return 0

    # Handle IMRaD section-aware calibration
    if args.imrad:
        from antislop.layers.section_calibrator import calibrate_imrad_manuscript
        imrad_rep = calibrate_imrad_manuscript(text, pipeline=pipeline)
        if args.json:
            print(json.dumps(imrad_rep.to_dict(), indent=2))
            return 0
        print("\n" + "=" * 65)
        print(f" AntiSlop IMRaD Manuscript Audit: {imrad_rep.overall_status} ({imrad_rep.overall_calibrated_score:.1f}/100)")
        print("=" * 65)
        print(f"Total Words: {imrad_rep.total_words:,} | Sections Detected: {imrad_rep.section_count}")
        for s in imrad_rep.sections:
            icon = "✓" if s.status == "PASSED" else ("⚠" if s.status == "FLAGGED" else "✖")
            print(f"  [{icon} {s.status:<7}] {s.title:<25} ({s.section_type}) -> Score: {s.calibrated_score:.1f}/100 ({s.diagnostics_count} tells) | {s.pacing_note}")
        print("\n" + imrad_rep.summary_verdict + "\n" + "=" * 65 + "\n")
        return 0

    # Handle Voice Drift Check
    if args.check_drift:
        from dataclasses import asdict
        from antislop.layers.voiceprint import VoiceprintProfile, analyze_voice_drift
        drift_p = Path(args.check_drift)
        if not drift_p.exists():
            print(f"Error: Voiceprint file not found: {args.check_drift}")
            return 1
        v_prof = VoiceprintProfile.from_dict(json.loads(drift_p.read_text(encoding="utf-8")))
        drift_rep = analyze_voice_drift(text, v_prof)
        if args.json:
            print(json.dumps(asdict(drift_rep), indent=2))
            return 0
        print("\n" + "=" * 65)
        print(f" AntiSlop Voice Drift Audit: {drift_rep.drift_status} (Drift: {drift_rep.overall_drift_score:.1f}%)")
        print("=" * 65)
        print(f"  Author Profile:     {drift_rep.author_name}")
        print(f"  Sentence Cadence:   Target {drift_rep.target_burstiness:.1f} vs Baseline {drift_rep.baseline_burstiness:.1f} (Delta: {drift_rep.metric_deltas.get('burstiness_delta', 0):+.1f})")
        print(f"  Lexical Entropy:    Target {drift_rep.target_entropy:.3f} vs Baseline {drift_rep.baseline_entropy:.3f}")
        print(f"  Mean Length:        Target {drift_rep.target_mean_length:.1f} words vs Baseline {drift_rep.baseline_mean_length:.1f} words")
        if drift_rep.anomalous_sentences:
            print(f"\n  [Stylistic Outlier Sentences (> 2.5 StdDev from author mean):]")
            for a in drift_rep.anomalous_sentences:
                print(f"    • S{a.sentence_index} ({a.word_count} words, z={a.z_score:+.1f}): \"{a.sentence_text}\" ({a.reason})")
        print("\n  Summary: " + drift_rep.summary_advice)
        print("=" * 65 + "\n")
        return 0

    report = pipeline.analyze(text, auto_sanitize=args.fix)

    # Handle badge generation
    if args.badge:
        score = int(round(report.score))
        color = "brightgreen" if score >= 85 else ("yellow" if score >= 60 else "red")
        badge_data = {
            "schemaVersion": 1,
            "label": "AI Quality",
            "message": f"{score}/100",
            "color": color,
        }
        Path(args.badge).write_text(json.dumps(badge_data, indent=2), encoding="utf-8")
        print(f"✓ Shields.io badge JSON written to: {args.badge}")

    # JSON output
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.status != "REJECTED" else 2

    # SARIF output (ISO/IEC 5338 standard)
    if args.sarif:
        from antislop.adapters.sarif_exporter import export_to_sarif
        sarif_data = export_to_sarif(report, file_uri=str(file_path or "input.txt"))
        print(json.dumps(sarif_data, indent=2))
        return 0 if report.status != "REJECTED" else 2

    # Human-readable CLI formatting
    status_symbol = "✓" if report.status == "PASSED" else ("⚠" if report.status == "FLAGGED" else "✖")
    print("\n" + "=" * 65)
    print(f" Anti-Slop Analysis: {status_symbol} {report.status} (Score: {report.score}/100)")
    print("=" * 65)

    m = report.metrics
    print(f"\n[Metrics & Readability Compliance]")
    print(f"  • Total Words:          {m.total_words}")
    print(f"  • Burstiness (Cadence): {m.burstiness} (Sentence-length StdDev)")
    print(f"  • Lexical Entropy:      {m.lexical_entropy} (0.0 to 1.0)")
    print(f"  • Flesch Reading Ease:  {m.flesch_reading_ease}/100 (Plain Writing Act)")
    print(f"  • Grade Level Equivalent: Grade {m.flesch_kincaid_grade} (Target: Grade 8-12)")
    print(f"  • Em-Dash Rate:         {m.em_dash_rate} per 1k words")
    print(f"  • Slop Density:         {m.slop_density:.1f}%")

    if report.diagnostics:
        print(f"\n[Diagnostics: {len(report.diagnostics)} issue(s) detected]")
        for d in report.diagnostics:
            sev = f"[{d.severity.value}]"
            print(f"  • {sev:<10} ({d.layer}) {d.rule_id}")
            print(f"    Message:    {d.message}")
            if d.match_text:
                preview = d.match_text.replace("\n", " ")
                if len(preview) > 60:
                    preview = preview[:57] + "..."
                print(f"    Found:      \"{preview}\"")
            if d.suggestion:
                print(f"    Suggestion: {d.suggestion}")
            print()
    else:
        print("\n[Diagnostics]\n  No AI slop or Unicode artifacts detected. Clean prose!")

    if args.fix:
        if args.output:
            Path(args.output).write_text(report.remediated_text or "", encoding="utf-8")
            print(f"Sanitized output written to {args.output}")
        elif not file_path:
            print("\n[Sanitized Output Preview]")
            print(report.remediated_text)

    print("=" * 65 + "\n")
    return 0 if report.status != "REJECTED" else 2


if __name__ == "__main__":
    sys.exit(main())
