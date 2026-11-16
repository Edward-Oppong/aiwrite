from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import SlopReport


SUPPORTED_EXTENSIONS = {".md", ".txt", ".markdown", ".rst"}


@dataclass
class FileScanSummary:
    path: str
    score: float
    status: str
    words: int
    diagnostics_count: int


@dataclass
class BatchScanReport:
    root_dir: str
    total_files: int
    total_words: int
    average_score: float
    passed_count: int
    flagged_count: int
    rejected_count: int
    top_cliches: List[Tuple[str, int]]
    file_summaries: List[FileScanSummary] = field(default_factory=list)

    def to_markdown(self) -> str:
        status_badge = "🟢 PASSED" if self.average_score >= 85 else ("🟡 FLAGGED" if self.average_score >= 60 else "🔴 REJECTED")
        lines = [
            f"# AntiSlop Repository Health Report",
            f"",
            f"**Directory:** `{self.root_dir}`  ",
            f"**Overall Status:** {status_badge} (**{self.average_score:.1f}/100**)  ",
            f"**Total Files Audited:** {self.total_files:,}  ",
            f"**Total Words Analyzed:** {self.total_words:,}  ",
            f"",
            f"## Repository Breakdown",
            f"- **Passed (>=85):** {self.passed_count} files",
            f"- **Flagged (60-84):** {self.flagged_count} files",
            f"- **Rejected (<60):** {self.rejected_count} files",
            f"",
            f"## Top Detected AI Cliches & Tells Across Repository",
            f"| Cliche / Pattern | Occurrences |",
            f"| :--- | :--- |",
        ]
        if self.top_cliches:
            for phrase, count in self.top_cliches:
                lines.append(f"| `{phrase}` | {count} |")
        else:
            lines.append("| *(None detected)* | 0 |")

        lines.extend([
            f"",
            f"## Audited Files",
            f"| File | Score | Status | Words | Issues |",
            f"| :--- | :--- | :--- | :--- | :--- |",
        ])
        for f in sorted(self.file_summaries, key=lambda x: x.score):
            icon = "✓" if f.status == "PASSED" else ("⚠" if f.status == "FLAGGED" else "✖")
            lines.append(f"| `{f.path}` | {f.score:.0f} | {icon} {f.status} | {f.words:,} | {f.diagnostics_count} |")

        return "\n".join(lines) + "\n"


class BatchScanner:
    """
    Scans entire documentation directories or code repositories.
    Calculates overall repository health and identifies systemic AI slop trends.
    """

    def __init__(self, config: Optional[AntislopConfig] = None):
        self.config = config or AntislopConfig()
        self.pipeline = AntislopPipeline(self.config)

    def scan_directory(self, root_path: str | Path, exclude_dirs: Optional[List[str]] = None) -> BatchScanReport:
        p = Path(root_path)
        excludes = set(exclude_dirs or [".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"])

        summaries: List[FileScanSummary] = []
        cliche_counter: Counter[str] = Counter()
        total_words = 0
        scores: List[float] = []

        passed = 0
        flagged = 0
        rejected = 0

        for dirpath, dirnames, filenames in os.walk(p):
            # Prune excluded directories in-place
            dirnames[:] = [d for d in dirnames if d not in excludes]

            for fname in filenames:
                fpath = Path(dirpath) / fname
                if fpath.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue

                try:
                    content = fpath.read_text(encoding="utf-8")
                except Exception:
                    continue

                if not content.strip():
                    continue

                report = self.pipeline.analyze(content, auto_sanitize=True)
                words = report.metrics.total_words
                total_words += words
                scores.append(report.score)

                if report.status == "PASSED":
                    passed += 1
                elif report.status == "FLAGGED":
                    flagged += 1
                else:
                    rejected += 1

                for d in report.diagnostics:
                    if d.match_text:
                        cliche_counter[d.match_text.strip().lower()] += 1

                rel_path = str(fpath.relative_to(p)) if p.is_dir() else str(fpath)
                summaries.append(
                    FileScanSummary(
                        path=rel_path,
                        score=report.score,
                        status=report.status,
                        words=words,
                        diagnostics_count=len(report.diagnostics),
                    )
                )

        avg_score = (sum(scores) / len(scores)) if scores else 100.0

        return BatchScanReport(
            root_dir=str(p),
            total_files=len(summaries),
            total_words=total_words,
            average_score=avg_score,
            passed_count=passed,
            flagged_count=flagged,
            rejected_count=rejected,
            top_cliches=cliche_counter.most_common(10),
            file_summaries=summaries,
        )
