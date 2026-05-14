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


def _run_helper_raw(file_path: str) -> Dict[str, Any]:
    """Invoke the Babel AST helper and return the parsed ``{defs, calls}`` dict.

    @param file_path: Absolute path to the JS, TS, JSX, or TSX file to parse.
    @returns: Dict with ``defs`` list and ``calls`` list from the helper output.
    @raises RuntimeError: When the helper process fails or returns invalid output.
    """
    try:
        completed = subprocess.run(
            ["node", _HELPER_PATH, file_path],
            cwd=_PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise RuntimeError(f"Node.js is required for JS/TS AST parsing: {exc}") from exc

    payload = completed.stdout.strip()
    if not payload:
        detail = completed.stderr.strip() or "AST helper returned no output"
        raise RuntimeError(detail)

    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"AST helper returned invalid JSON: {exc}") from exc

    if completed.returncode != 0:
        message = ""
        if isinstance(data, dict):
            raw_message = data.get("error")
            if raw_message is not None:
                message = str(raw_message)
        raise RuntimeError(message or completed.stderr.strip() or "AST parser failed")

    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError(str(data["error"]))

    # New helper format: {defs: [...], calls: [...]}
    if isinstance(data, dict):
        defs = [cast(Dict[str, Any], item) for item in (data.get("defs") or []) if isinstance(item, dict)]
        calls = [cast(Dict[str, Any], item) for item in (data.get("calls") or []) if isinstance(item, dict)]
        return {"defs": defs, "calls": calls}

    # Legacy list format (fallback for older helper versions)
    if isinstance(data, list):
        return {
            "defs": [cast(Dict[str, Any], item) for item in data if isinstance(item, dict)],
            "calls": [],
        }

    raise RuntimeError("AST helper returned an unexpected payload")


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
