from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Ensure package root is on sys.path
_pkg_root = Path(__file__).resolve().parent.parent
if str(_pkg_root) not in sys.path:
    sys.path.insert(0, str(_pkg_root))

from typing import List, Tuple

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline

# ANSI Colors
C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_CYAN = "\033[96m"
C_DIM = "\033[2m"


def is_binary_file(filepath: Path) -> bool:
    try:
        with open(filepath, "tr", encoding="utf-8") as check_file:
            check_file.read(1024)
            return False
    except (UnicodeDecodeError, OSError):
        return True


def run_pre_commit() -> int:
    parser = argparse.ArgumentParser(
        prog="antislop-pre-commit",
        description="AntiSlop Git Pre-Commit Hook: Block AI slop from entering your repository.",
    )
    parser.add_argument("files", nargs="+", help="Files to inspect")
    parser.add_argument("--fix", action="store_true", help="Auto-remediate files in-place before committing")
    parser.add_argument("--strict", action="store_true", help="Strict mode: block commit on any score < 60 (default: blocks on CRITICAL leaks or score < 40)")
    parser.add_argument("-c", "--config", help="Path to custom antislop.json configuration")

    args = parser.parse_args()

    # Load configuration
    config_path = args.config
    if not config_path and Path(".antislop.json").exists():
        config_path = ".antislop.json"

    if config_path and Path(config_path).exists():
        config = AntislopConfig.load_file(config_path)
    else:
        config = AntislopConfig()

    pipeline = AntislopPipeline(config)

    has_rejections = False
    results: List[Tuple[str, str, float, int]] = []

    print(f"\n{C_BOLD}=== AntiSlop Pre-Commit Hook ==={C_RESET}")

    for file_str in args.files:
        filepath = Path(file_str)
        if not filepath.is_file():
            continue

        if is_binary_file(filepath):
            print(f"  {C_DIM}SKIP (binary): {filepath}{C_RESET}")
            continue

        try:
            content = filepath.read_text(encoding="utf-8")
        except Exception as e:
            print(f"  {C_YELLOW}SKIP (read error): {filepath} - {e}{C_RESET}")
            continue

        report = pipeline.analyze(content, auto_sanitize=True, deep_fix=args.fix)
        results.append((str(filepath), report.status, report.score, len(report.diagnostics)))

        has_critical = any(d.severity.value == "CRITICAL" for d in report.diagnostics)
        is_blocked = has_critical or (report.status == "REJECTED" if args.strict else report.score < 40.0)

        if is_blocked:
            has_rejections = True
            print(f"  {C_RED}✖ BLOCKED{C_RESET} {filepath} {C_RED}(Score: {report.score:.0f}/100, {len(report.diagnostics)} issue(s)){C_RESET}")
            for d in report.diagnostics:
                print(f"    {C_RED}• [{d.severity.value}] {d.rule_id}:{C_RESET} {d.message}")
                if d.match_text:
                    preview = d.match_text.replace("\n", " ")[:60]
                    print(f"      {C_DIM}Found: \"{preview}\"{C_RESET}")
        elif report.status == "FLAGGED" or (report.status == "REJECTED" and not args.strict):
            print(f"  {C_YELLOW}⚠ ADVISORY{C_RESET} {filepath} {C_YELLOW}(Score: {report.score:.0f}/100, {len(report.diagnostics)} issue(s) - non-blocking){C_RESET}")
            for d in report.diagnostics[:3]:
                print(f"    {C_DIM}• [{d.severity.value}] {d.rule_id}: {d.message}{C_RESET}")
            if len(report.diagnostics) > 3:
                print(f"    {C_DIM}• ...and {len(report.diagnostics) - 3} more issues{C_RESET}")
        else:  # PASSED
            print(f"  {C_GREEN}✓ PASSED{C_RESET} {filepath} {C_DIM}(Score: {report.score:.0f}/100){C_RESET}")

        if args.fix and report.remediated_text and report.remediated_text != content:
            filepath.write_text(report.remediated_text, encoding="utf-8")
            print(f"    {C_CYAN}↳ Auto-fixed and wrote changes to {filepath}{C_RESET}")

    # Summary table
    print(f"\n{C_BOLD}--- Pre-Commit Summary ---{C_RESET}")
    print(f"  {'File':<40} {'Status':<12} {'Score':<8} {'Issues':<8}")
    print("  " + "-" * 70)
    for fn, stat, sc, count in results:
        stat_color = C_GREEN if stat == "PASSED" else (C_YELLOW if stat == "FLAGGED" else C_RED)
        print(f"  {fn:<40} {stat_color}{stat:<12}{C_RESET} {sc:<8.0f} {count:<8}")
    print()

    if has_rejections:
        print(f"{C_RED}{C_BOLD}Commit blocked! One or more files were REJECTED due to heavy AI slop or leaked delimiters.{C_RESET}")
        print(f"{C_DIM}Tip: Run 'python -m antislop --fix <file>' or use '--fix' with pre-commit to apply auto-remediation.{C_RESET}\n")
        return 1

    print(f"{C_GREEN}{C_BOLD}All files checked. Clean to commit!{C_RESET}\n")
    return 0


if __name__ == "__main__":
    sys.exit(run_pre_commit())
