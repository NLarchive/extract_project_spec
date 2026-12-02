"""
js_parser.py
AST-backed JavaScript and TypeScript parser.

Uses a small Node.js helper powered by @babel/parser to extract classes,
methods, functions, constants, and test blocks from JS/TS source files.

Returns list of dicts: name, type, parent, signature, docstring, line
  type ∈ {'class', 'function', 'method', 'constant', 'describe', 'test'}
"""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any, Dict, List, cast

# Directory that contains this parser module and the bundled Node helper.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Absolute path to the Babel-based helper used for JS/TS AST extraction.
_HELPER_PATH = os.path.join(_SCRIPT_DIR, "js_ast_helper.mjs")
# Project root used as the Node subprocess working directory.
_PROJECT_ROOT = os.path.dirname(_SCRIPT_DIR)


# Bounds apply to direct parser calls as well as calls through the dispatcher.
MAX_FILE_BYTES = 300_000
HELPER_TIMEOUT_SECONDS = 15.0
MAX_BATCH_TIMEOUT_SECONDS = 120.0


class JavaScriptParserError(RuntimeError):
    """A bounded, actionable failure from the JS/TS parsing backend."""

    def __init__(self, message: str, diagnostic_code: str) -> None:
        super().__init__(message)
        self.diagnostic_code = diagnostic_code


def _check_size(file_path: str) -> None:
    try:
        size = os.path.getsize(file_path)
    except OSError as exc:
        raise JavaScriptParserError(f"Cannot read JavaScript/TypeScript input: {exc}", "js-input-unavailable") from exc
    if size > MAX_FILE_BYTES:
        raise JavaScriptParserError(
            f"JavaScript/TypeScript input exceeds the {MAX_FILE_BYTES}-byte limit",
            "js-file-too-large",
        )


def _invoke_helper(arguments: List[str], *, input_text: str | None = None, timeout: float = HELPER_TIMEOUT_SECONDS) -> Any:
    try:
        completed = subprocess.run(
            ["node", _HELPER_PATH, *arguments], cwd=_PROJECT_ROOT,
            input=input_text, capture_output=True, encoding="utf-8", check=False, timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise JavaScriptParserError(f"JavaScript/TypeScript parsing timed out after {timeout:g} seconds", "js-parser-timeout") from exc
    except OSError as exc:
        raise JavaScriptParserError(f"Node.js is required for JS/TS AST parsing: {exc}", "js-runtime-unavailable") from exc

    payload = completed.stdout.strip()
    if not payload:
        detail = completed.stderr.strip() or "AST helper returned no output"
        missing_backend = "babel_parser.cjs" in detail and any(token in detail for token in ("MODULE_NOT_FOUND", "ERR_MODULE_NOT_FOUND", "Cannot find module"))
        raise JavaScriptParserError(detail, "js-backend-unavailable" if missing_backend else "js-helper-failed")
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise JavaScriptParserError(f"AST helper returned invalid JSON: {exc}", "js-helper-invalid-output") from exc
    if completed.returncode != 0 or (isinstance(data, dict) and data.get("error")):
        message = str(data.get("error") or "") if isinstance(data, dict) else ""
        raise JavaScriptParserError(message or completed.stderr.strip() or "AST parser failed", "js-helper-failed")
    return data


def _normalize_helper_report(data: Any) -> Dict[str, Any]:
    if isinstance(data, dict) and data.get("error"):
        raise JavaScriptParserError(str(data["error"]), "js-helper-failed")
    if isinstance(data, dict):
        defs = [cast(Dict[str, Any], item) for item in (data.get("defs") or []) if isinstance(item, dict)]
        calls = [cast(Dict[str, Any], item) for item in (data.get("calls") or []) if isinstance(item, dict)]
        return {"defs": defs, "calls": calls}
    if isinstance(data, list):
        return {"defs": [cast(Dict[str, Any], item) for item in data if isinstance(item, dict)], "calls": []}
    raise JavaScriptParserError("AST helper returned an unexpected payload", "js-helper-invalid-output")


def _run_helper_raw(file_path: str) -> Dict[str, Any]:
    """Run the single-file helper with input-size and execution-time limits."""
    _check_size(file_path)
    return _normalize_helper_report(_invoke_helper([os.path.abspath(file_path)]))


def parse_reports(file_paths: List[str]) -> List[Dict[str, Any]]:
    """Parse multiple files in one helper process, preserving input order.

    The operation has an overall timeout; a failure raises JavaScriptParserError
    instead of returning an incomplete batch. Each file has the same size limit
    and output format as parse_report().
    """
    if not file_paths:
        return []
    for path in file_paths:
        _check_size(path)
    timeout = min(MAX_BATCH_TIMEOUT_SECONDS, HELPER_TIMEOUT_SECONDS * len(file_paths))
    absolute_paths = [os.path.abspath(path) for path in file_paths]
    data = _invoke_helper(["--batch"], input_text=json.dumps(absolute_paths), timeout=timeout)
    if not isinstance(data, list) or len(data) != len(file_paths):
        raise JavaScriptParserError("AST helper returned an invalid batch", "js-helper-invalid-output")
    reports = []
    for path, item in zip(file_paths, data):
        try:
            reports.append(_normalize_helper_report(item))
        except JavaScriptParserError as exc:
            raise JavaScriptParserError(f"Failed to parse {path}: {exc}", exc.diagnostic_code) from exc
    return reports


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a JavaScript or TypeScript file into definition entries.

    @param file_path: Absolute path to the JS, TS, JSX, or TSX file to parse.
    @returns: Ordered definition entries for classes, methods, functions, constants, and test blocks.
    """
    return _run_helper_raw(file_path)["defs"]


def parse_report(file_path: str) -> Dict[str, Any]:
    """Parse a JavaScript or TypeScript file and return defs plus call-site data.

    @param file_path: Absolute path to the JS, TS, JSX, or TSX file to parse.
    @returns: Dict with ``defs`` (definition list) and ``calls`` (call-site list).
    """
    return _run_helper_raw(file_path)
