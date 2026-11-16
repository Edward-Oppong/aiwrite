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
    parser.add_argument("-o", "--output", help="Write cleaned/remediated output to file")
    parser.add_argument("-c", "--config", help="Path to custom antislop.json configuration")
    parser.add_argument("--update", action="store_true", help="Sync latest community rulesets and AI slop patterns from remote feeds")

    args = parser.parse_args()

    # Load configuration
    if args.config:
        config = AntislopConfig.load_file(args.config)
    else:
        config = AntislopConfig()

    pipeline = AntislopPipeline(config)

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

    if file_path:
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

    report = pipeline.analyze(text, auto_sanitize=args.fix)

    # JSON output
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.status != "REJECTED" else 2

    # Human-readable CLI formatting
    status_symbol = "✓" if report.status == "PASSED" else ("⚠" if report.status == "FLAGGED" else "✖")
    print("\n" + "=" * 65)
    print(f" Anti-Slop Analysis: {status_symbol} {report.status} (Score: {report.score}/100)")
    print("=" * 65)

    m = report.metrics
    print(f"\n[Metrics]")
    print(f"  • Total Words:         {m.total_words}")
    print(f"  • Burstiness (Cadence):{m.burstiness} (Sentence-length StdDev)")
    print(f"  • Lexical Entropy:     {m.lexical_entropy} (0.0 to 1.0)")
    print(f"  • Em-Dash Rate:        {m.em_dash_rate} per 1k words")
    print(f"  • Slop Density:        {m.slop_density:.1f}%")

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
