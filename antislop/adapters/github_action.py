"""
github_action.py — GitHub Action & CI/CD Review Bot Runner
===========================================================
Scans pull requests, modified documentation, and academic manuscripts
in CI/CD pipelines (GitHub Actions, GitLab CI, Bitbucket Pipelines).
Generates GitHub step summaries and inline annotations (::warning / ::error)
on pull requests to stop AI slop from merging into production repos.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import DiagnosticSeverity, SlopReport


def run_github_action_audit(
    files: List[Path],
    fail_under: float = 75.0,
    pipeline: Optional[AntislopPipeline] = None,
) -> int:
    """
    Evaluates list of markdown/text/latex files and emits GitHub Actions workflow commands.
    Returns exit code (0 = passed, 1 = quality score below threshold).
    """
    pipe = pipeline or AntislopPipeline()
    total_evaluated = 0
    scores = []
    summary_rows = []

    for fpath in files:
        if not fpath.exists() or fpath.is_dir():
            continue
        try:
            content = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        words = len(content.split())
        if words < 30:
            continue

        total_evaluated += 1
        rep = pipe.analyze(content, auto_sanitize=False)
        scores.append(rep.score)

        status_icon = "✅" if rep.score >= 85.0 else ("⚠️" if rep.score >= 60.0 else "❌")
        summary_rows.append(
            f"| `{fpath.as_posix()}` | **{rep.score:.0f}**/100 | {status_icon} {rep.status} | {len(rep.diagnostics)} | {rep.metrics.burstiness:.1f} |"
        )

        # Output GitHub Actions workflow annotations
        # Syntax: ::warning file={name},line={line},title={title}::{message}
        lines = content.split("\n")
        for d in rep.diagnostics:
            line_no = 1
            if d.match_text:
                for idx, line_str in enumerate(lines, 1):
                    if d.match_text in line_str:
                        line_no = idx
                        break

            level = "error" if d.severity in (DiagnosticSeverity.CRITICAL, DiagnosticSeverity.HIGH) else "warning"
            sugg_str = f" Suggested: {d.suggestion}" if d.suggestion else ""
            print(f"::{level} file={fpath.as_posix()},line={line_no},title=[AntiSlop] {d.rule_id}::{d.message}{sugg_str}")

    avg_score = sum(scores) / len(scores) if scores else 100.0

    # Write GITHUB_STEP_SUMMARY if env variable is set
    step_summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary_file:
        summary_md = (
            f"## 🛡️ AntiSlop Quality Audit Report\n\n"
            f"- **Evaluated Files:** {total_evaluated}\n"
            f"- **Average Manuscript Score:** **{avg_score:.1f} / 100**\n"
            f"- **Quality Gate Target:** {fail_under:.0f} / 100\n\n"
            f"| File | Score | Status | Tells | Burstiness |\n"
            f"|---|---|---|---|---|\n"
            + "\n".join(summary_rows)
            + "\n\n"
            f"> *Evaluated with AntiSlop deterministic forensic engine v1.1.0*\n"
        )
        try:
            with open(step_summary_file, "a", encoding="utf-8") as f:
                f.write(summary_md)
        except Exception:
            pass

    print(f"\nAntiSlop CI: Evaluated {total_evaluated} file(s). Average Score: {avg_score:.1f}/100.")
    if avg_score < fail_under:
        print(f"❌ FAILED: Average score ({avg_score:.1f}) is below quality gate threshold ({fail_under:.0f}).")
        return 1

    print("✅ PASSED: Document quality complies with editorial threshold.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="AntiSlop GitHub Action & CI Runner")
    parser.add_argument("paths", nargs="*", default=["."], help="Files or directories to scan")
    parser.add_argument("--fail-under", type=float, default=75.0, help="Fail CI build if average score is below this value")
    args = parser.parse_args()

    target_files: List[Path] = []
    for p in args.paths:
        path_obj = Path(p)
        if path_obj.is_file():
            target_files.append(path_obj)
        elif path_obj.is_dir():
            for ext in ("*.md", "*.txt", "*.tex", "*.typ"):
                target_files.extend(path_obj.rglob(ext))

    sys.exit(run_github_action_audit(target_files, fail_under=args.fail_under))


if __name__ == "__main__":
    main()
