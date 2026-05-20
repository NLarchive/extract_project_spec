"""Diagnostics and completeness helpers for normalized parser reports."""

from __future__ import annotations

from typing import Any, Dict, List


def make_diagnostic(level: str, code: str, message: str) -> Dict[str, str]:
    """Build a normalized parser diagnostic record."""

    return {"level": level, "code": code, "message": message}


def diagnostic_note_defs(diagnostics: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Convert diagnostics into note entries for visible file-structure output."""

    notes: List[Dict[str, Any]] = []
    for diagnostic in diagnostics:
        level = diagnostic.get("level", "info")
        if level not in {"error", "warning"}:
            continue
        message = diagnostic.get("message", "parser diagnostic")
        notes.append(
            {
                "name": f"({level}: {diagnostic.get('code', 'diagnostic')})",
                "type": "note",
                "parent": "",
                "signature": f"[{level}] {message}",
                "docstring": "",
                "line": 0,
            }
        )
    return notes


def evaluate_completeness(
    abs_path: str,
    parser_meta: Dict[str, Any],
    defs: List[Dict[str, Any]],
    diagnostics: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Evaluate completeness gates for major structured format classes."""

    _ = abs_path
    format_detail = str(parser_meta.get("format_detail") or "")
    format_class = str(parser_meta.get("format_class") or "")
    has_error = any(item.get("level") == "error" for item in diagnostics)
    status = "not-applicable"
    criteria: List[str] = []
    notes: List[str] = []
    if format_detail == "json":
        criteria = ["valid JSON document", "top-level JSON structure extracted"]
        if has_error:
            status = "failed"
        elif any(item.get("type") in {"json-key", "json-array"} for item in defs):
            status = "complete"
        else:
            status = "partial"
            notes.append(
                "The document parsed but no top-level JSON keys or root array summary were emitted."
            )
    elif format_detail == "yaml":
        criteria = ["valid YAML document", "top-level YAML structure extracted"]
        if has_error:
            status = "failed"
        elif parser_meta.get("parser_mode") == "regex-fallback":
            status = "partial"
            notes.append("Regex fallback mode reduces trust for nested YAML structures.")
        elif any(str(item.get("type", "")).startswith("yaml-") for item in defs):
            status = "complete"
        else:
            status = "partial"
            notes.append("YAML parsed successfully but no top-level keys were emitted.")
    elif format_class == "template" and parser_meta.get("family") != "code":
        criteria = ["template file exposes structural anchors"]
        if any(item.get("type") != "note" for item in defs):
            status = "complete"
        else:
            status = "partial"
            notes.append("Template file was detected but yielded no named structural anchors.")
    return {"status": status, "criteria": criteria, "notes": notes}
