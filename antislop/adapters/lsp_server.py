"""
lsp_server.py — Language Server Protocol (LSP) Server for AntiSlop
==================================================================
Implements a standard LSP server (JSON-RPC 2.0 over stdio) that provides
real-time squiggly diagnostics, warnings, and code-action quick fixes
directly inside VS Code, Cursor, Neovim, Emacs, and Sublime Text
for Markdown (.md), LaTeX (.tex), Typst (.typ), and plain text (.txt) files.

Usage:
------
    python -m antislop.adapters.lsp_server
    antislop --lsp
"""

from __future__ import annotations

import io
import json
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.core.types import Diagnostic, DiagnosticSeverity


class AntiSlopLSPServer:
    """
    Language Server Protocol v3.17 server for AntiSlop.
    Communicates via standard JSON-RPC 2.0 framing over stdin/stdout.
    """

    def __init__(self, pipeline: Optional[AntislopPipeline] = None):
        self.pipeline = pipeline or AntislopPipeline()
        self.documents: Dict[str, str] = {}
        self.is_running = True

    def run(self):
        """Main event loop reading Content-Length framed JSON-RPC messages from stdin."""
        reader = sys.stdin.buffer
        while self.is_running:
            header_line = reader.readline()
            if not header_line:
                break
            header_str = header_line.decode("latin1").strip()
            if not header_str:
                continue

            content_length = 0
            if header_str.lower().startswith("content-length:"):
                content_length = int(header_str.split(":", 1)[1].strip())

            # Read remaining headers until empty line \r\n
            while True:
                line = reader.readline()
                if not line or line.strip() == b"":
                    break

            # Read payload
            body_bytes = reader.read(content_length)
            if not body_bytes:
                break

            try:
                msg = json.loads(body_bytes.decode("utf-8"))
                self._handle_message(msg)
            except Exception:
                pass

    def _send_response(self, response_dict: Dict[str, Any]):
        body = json.dumps(response_dict, ensure_ascii=False)
        body_bytes = body.encode("utf-8")
        header = f"Content-Length: {len(body_bytes)}\r\n\r\n".encode("latin1")
        sys.stdout.buffer.write(header + body_bytes)
        sys.stdout.buffer.flush()

    def _handle_message(self, msg: Dict[str, Any]):
        method = msg.get("method")
        msg_id = msg.get("id")
        params = msg.get("params", {})

        # Requests (require response with matching id)
        if method == "initialize":
            self._handle_initialize(msg_id)
        elif method == "shutdown":
            self._send_response({"jsonrpc": "2.0", "id": msg_id, "result": None})
        elif method == "textDocument/codeAction":
            self._handle_code_action(msg_id, params)
        # Notifications (no response needed)
        elif method == "initialized":
            pass
        elif method == "exit":
            self.is_running = False
            sys.exit(0)
        elif method in ("textDocument/didOpen", "textDocument/didChange", "textDocument/didSave"):
            self._handle_document_update(method, params)

    def _handle_initialize(self, msg_id: Any):
        capabilities = {
            "textDocumentSync": 1,  # 1 = Full sync
            "codeActionProvider": True,
        }
        self._send_response({
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "capabilities": capabilities,
                "serverInfo": {"name": "AntiSlop Language Server", "version": "1.1.0"},
            },
        })

    def _handle_document_update(self, method: str, params: Dict[str, Any]):
        text_doc = params.get("textDocument", {})
        uri = text_doc.get("uri", "")

        if method == "textDocument/didOpen":
            text = text_doc.get("text", "")
            self.documents[uri] = text
        elif method == "textDocument/didChange":
            content_changes = params.get("contentChanges", [])
            if content_changes:
                # Full sync: the last change holds full text
                text = content_changes[-1].get("text", "")
                self.documents[uri] = text
            else:
                text = self.documents.get(uri, "")
        elif method == "textDocument/didSave":
            text = params.get("text", self.documents.get(uri, ""))
            if text:
                self.documents[uri] = text

        current_text = self.documents.get(uri, "")
        if current_text:
            self._publish_diagnostics(uri, current_text)

    def _publish_diagnostics(self, uri: str, text: str):
        report = self.pipeline.analyze(text, auto_sanitize=False)
        lsp_diags: List[Dict[str, Any]] = []

        lines = text.split("\n")
        # Build line offsets for accurate line/char calculation
        line_offsets = []
        cur_offset = 0
        for l in lines:
            line_offsets.append(cur_offset)
            cur_offset += len(l) + 1

        def _offset_to_pos(off: int) -> Tuple[int, int]:
            for line_no in range(len(line_offsets) - 1, -1, -1):
                if off >= line_offsets[line_no]:
                    return line_no, off - line_offsets[line_no]
            return 0, 0

        # Severity mapping: 1=Error, 2=Warning, 3=Info, 4=Hint
        sev_map = {
            DiagnosticSeverity.CRITICAL: 1,
            DiagnosticSeverity.HIGH: 1,
            DiagnosticSeverity.MEDIUM: 2,
            DiagnosticSeverity.LOW: 3,
            DiagnosticSeverity.INFO: 4,
        }

        for d in report.diagnostics:
            match_txt = d.match_text or ""
            start_line, start_char = 0, 0
            end_line, end_char = 0, len(lines[0]) if lines else 0

            # Find occurrence line & char if match_text is present
            if match_txt and match_txt in text:
                idx = text.find(match_txt)
                start_line, start_char = _offset_to_pos(idx)
                end_line, end_char = _offset_to_pos(idx + len(match_txt))

            lsp_diags.append({
                "range": {
                    "start": {"line": start_line, "character": start_char},
                    "end": {"line": end_line, "character": end_char},
                },
                "severity": sev_map.get(d.severity, 2),
                "code": d.rule_id,
                "source": f"AntiSlop ({d.layer})",
                "message": f"[{d.rule_id}] {d.message}" + (f" -> Suggestion: {d.suggestion}" if d.suggestion else ""),
                "data": {"match_text": match_txt, "suggestion": d.suggestion},
            })

        # Send notification
        self._send_response({
            "jsonrpc": "2.0",
            "method": "textDocument/publishDiagnostics",
            "params": {"uri": uri, "diagnostics": lsp_diags},
        })

    def _handle_code_action(self, msg_id: Any, params: Dict[str, Any]):
        uri = params.get("textDocument", {}).get("uri", "")
        context = params.get("context", {})
        diagnostics = context.get("diagnostics", [])

        actions = []
        for diag in diagnostics:
            data = diag.get("data", {})
            suggestion = data.get("suggestion")
            if suggestion and "," in suggestion:
                cand = suggestion.split(",")[0].strip()
            elif suggestion:
                cand = suggestion.strip()
            else:
                cand = None

            if cand and not any(cand.lower().startswith(x) for x in ("describe", "omit", "state")):
                actions.append({
                    "title": f"AntiSlop: Replace with '{cand}'",
                    "kind": "quickfix",
                    "diagnostics": [diag],
                    "isPreferred": True,
                    "edit": {
                        "changes": {
                            uri: [
                                {
                                    "range": diag["range"],
                                    "newText": cand,
                                }
                            ]
                        }
                    },
                })

        self._send_response({"jsonrpc": "2.0", "id": msg_id, "result": actions})


def main():
    server = AntiSlopLSPServer()
    server.run()


if __name__ == "__main__":
    main()
