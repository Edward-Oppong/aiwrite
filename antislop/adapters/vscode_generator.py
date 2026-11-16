"""
vscode_generator.py — VS Code / Cursor IDE Integration Manifest
================================================================
Generates workspace settings and task configurations for VS Code and Cursor,
allowing real-time inline diagnostics, SARIF scanning on save, and Vale integration.
"""

from __future__ import annotations

import json
from pathlib import Path


def generate_vscode_config(target_dir: Path | str = ".") -> Path:
    """
    Creates a .vscode/settings.json configured to run AntiSlop SARIF scans
    and Vale style checking inside VS Code and Cursor.
    """
    vscode_dir = Path(target_dir) / ".vscode"
    vscode_dir.mkdir(parents=True, exist_ok=True)

    settings = {
        "vale.core.useCLI": True,
        "vale.valeCLI.path": "vale",
        "sarif-viewer.openFile": True,
        "files.associations": {
            "*.md": "markdown",
            "*.tex": "latex",
            "*.typ": "typst"
        },
        "editor.wordWrap": "on",
    }

    tasks = {
        "version": "2.0.0",
        "tasks": [
            {
                "label": "AntiSlop: Scan Current File",
                "type": "shell",
                "command": "python",
                "args": ["-m", "antislop.cli", "-f", "${file}", "--sarif", "${workspaceFolder}/.antislop.sarif"],
                "group": "build",
                "presentation": {
                    "echo": True,
                    "reveal": "silent",
                    "focus": False,
                    "panel": "shared"
                },
                "problemMatcher": []
            },
            {
                "label": "AntiSlop: Auto-Fix Current File",
                "type": "shell",
                "command": "python",
                "args": ["-m", "antislop.cli", "-f", "${file}", "--fix", "-o", "${file}"],
                "problemMatcher": []
            }
        ]
    }

    settings_file = vscode_dir / "settings.json"
    tasks_file = vscode_dir / "tasks.json"

    settings_file.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    tasks_file.write_text(json.dumps(tasks, indent=2), encoding="utf-8")

    return vscode_dir
