from __future__ import annotations

import json
from typing import Any, Dict, List

from antislop.core.types import DiagnosticSeverity, SlopReport


SEVERITY_TO_SARIF_LEVEL = {
    DiagnosticSeverity.CRITICAL: "error",
    DiagnosticSeverity.HIGH: "error",
    DiagnosticSeverity.MEDIUM: "warning",
    DiagnosticSeverity.LOW: "note",
    DiagnosticSeverity.INFO: "note",
}


def export_to_sarif(report: SlopReport, file_uri: str = "document.md") -> Dict[str, Any]:
    """
    Exports an AntiSlop report to the OASIS SARIF v2.1.0 standard (ISO/IEC 5338).
    Allows direct ingestion by GitHub Code Scanning, GitLab Security, and enterprise CI/CD.
    """
    rules_dict: Dict[str, Dict[str, Any]] = {}
    results: List[Dict[str, Any]] = []

    for d in report.diagnostics:
        level = SEVERITY_TO_SARIF_LEVEL.get(d.severity, "warning")
        
        # Register rule if not already present
        if d.rule_id not in rules_dict:
            rules_dict[d.rule_id] = {
                "id": d.rule_id,
                "name": d.rule_id,
                "shortDescription": {"text": d.message},
                "defaultConfiguration": {"level": level},
                "properties": {
                    "layer": d.layer,
                    "category": d.metadata.get("category", "ai_slop"),
                },
            }

        start_char, end_char = d.span
        results.append({
            "ruleId": d.rule_id,
            "level": level,
            "message": {
                "text": f"{d.message}" + (f" (Suggestion: {d.suggestion})" if d.suggestion else "")
            },
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": file_uri},
                        "region": {
                            "charOffset": start_char,
                            "charLength": max(1, end_char - start_char),
                        },
                    }
                }
            ],
        })

    return {
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "AntiSlop",
                        "version": "1.0.0",
                        "informationUri": "https://github.com/antislop/antislop",
                        "rules": list(rules_dict.values()),
                    }
                },
                "results": results,
                "properties": {
                    "antiSlopScore": report.score,
                    "status": report.status,
                    "fleschReadingEase": report.metrics.flesch_reading_ease,
                    "fleschKincaidGrade": report.metrics.flesch_kincaid_grade,
                    "burstiness": report.metrics.burstiness,
                    "entropy": report.metrics.lexical_entropy,
                    "complianceNotice": "AntiSlop measures stylistic hygiene, informational density, and sentence cadence. Not probabilistic proof of AI generation.",
                },
            }
        ],
    }
