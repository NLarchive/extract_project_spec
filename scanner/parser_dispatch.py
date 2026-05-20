"""Thin parser dispatch layer — parse_file_report and parse_file only."""
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false, reportConstantRedefinition=false, reportUnusedFunction=false, reportPrivateUsage=false

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, cast

from scanner import registry as _registry
from scanner import report_diagnostics as _report_diagnostics
from scanner import report_normalize as _report_normalize
from scanner import trust_policy as _trust_policy
from scanner.report_contracts import FileReport, as_file_report, empty_file_report

# ── Path classification hints ───────────────────────────────────────────────
_TEMPLATE_PATH_RE = _report_normalize._TEMPLATE_PATH_RE
_SCHEMA_PATH_RE = _report_normalize._SCHEMA_PATH_RE
_TASK_METADATA_PATH_RE = _report_normalize._TASK_METADATA_PATH_RE

_MAX_FILE_BYTES = 300_000

__all__ = [
    "parse_file_report",
    "parse_file",
]


# ── Parser dispatch ─────────────────────────────────────────────────────────

def _get_parser(module_name: str) -> Optional[Any]:
    """Import and cache a parser module by name."""
    return _registry.get_parser(module_name)


def _parser_spec_metadata(module_name: str) -> Dict[str, Any]:
    """Return parser registry metadata for a parser module."""
    return _registry.parser_spec_metadata_internal(module_name)


def _classify_file(abs_path: str, module_name: str) -> Dict[str, Any]:
    """Classify a file into parser family and graph subgroup metadata."""
    meta = _parser_spec_metadata(module_name)
    rel_posix = abs_path.replace("\\", "/").lower()
    format_class = meta.get("format_class", "unknown")
    if _TASK_METADATA_PATH_RE.search(rel_posix):
        format_class = "task-metadata"
    elif _SCHEMA_PATH_RE.search(rel_posix):
        format_class = "schema"
    elif _TEMPLATE_PATH_RE.search(rel_posix):
        format_class = "template"
    return {
        **meta,
        "format_class": format_class,
        "group_path": [
            meta.get("family", "unknown"),
            format_class,
            meta.get("format_detail", "unknown"),
        ],
    }


def _collect_parser_diagnostics(
    abs_path: str,
    parser_meta: Dict[str, Any],
    defs: List[Dict[str, Any]],
    content: Optional[str] = None,
) -> List[Dict[str, str]]:
    """Collect explicit parse diagnostics for formats with silent fallbacks."""
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = _report_normalize.read_text_file(abs_path)
    if not content.strip():
        return []
    diagnostics: List[Dict[str, str]] = []
    if ext == ".json":
        try:
            json.loads(content)
        except json.JSONDecodeError as exc:
            diagnostics.append(
                _report_diagnostics.make_diagnostic(
                    "error", "invalid-json",
                    f"JSON parse failed at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                )
            )
    elif ext in {".yml", ".yaml"}:
        if parser_meta.get("parser_mode") == "regex-fallback":
            diagnostics.append(
                _report_diagnostics.make_diagnostic(
                    "warning", "yaml-regex-fallback",
                    "PyYAML is unavailable; YAML extraction is running in regex fallback mode.",
                )
            )
        else:
            try:
                import yaml as _yaml  # type: ignore
                _yaml.safe_load(content)
            except Exception as exc:  # noqa: BLE001
                diagnostics.append(
                    _report_diagnostics.make_diagnostic("error", "invalid-yaml", f"YAML parse failed: {exc}")
                )
    elif ext == ".py":
        try:
            ast.parse(content, filename=abs_path)
        except SyntaxError as exc:
            diagnostics.append(
                _report_diagnostics.make_diagnostic(
                    "error", "invalid-python",
                    f"Python parse failed at line {exc.lineno}: {exc.msg}",
                )
            )
    elif ext in {".csv", ".tsv"} and not defs:
        diagnostics.append(
            _report_diagnostics.make_diagnostic(
                "warning", "tabular-header-missing",
                "No delimited header row could be identified for this tabular file.",
            )
        )
    module_name = str(parser_meta.get("module_name") or "")
    mod = _get_parser(module_name) if module_name else None
    status = _trust_policy.parser_capability_status(mod)
    if status.get("warning"):
        diagnostics.append(
            _report_diagnostics.make_diagnostic(
                "warning",
                str(status.get("code") or "parser-capability-fallback"),
                str(status.get("message") or "Runtime parser capability fallback is active."),
            )
        )
    return diagnostics


def parse_file_report(abs_path: str) -> FileReport:
    """Parse one file and return the normalized report plus derived metadata."""
    posix_path = abs_path.replace("\\", "/")
    ext = Path(abs_path).suffix.lower()
    module_name = _registry.ext_map_ref().get(ext)
    if module_name is None:
        payload = empty_file_report()
        payload["path"] = posix_path
        return payload
    if os.path.getsize(abs_path) > _MAX_FILE_BYTES:
        payload = empty_file_report()
        payload["path"] = posix_path
        payload["defs"] = [
            {
                "name": "(file too large \u2014 skipped)",
                "type": "note",
                "parent": "",
                "signature": "",
                "docstring": "",
                "line": 0,
            }
        ]
        return payload
    mod = _get_parser(module_name)
    if mod is None:
        payload = empty_file_report()
        payload["path"] = posix_path
        return payload
    parser_meta = _classify_file(abs_path, module_name)
    diagnostics: List[Dict[str, str]] = []
    try:
        raw: Any
        if hasattr(mod, "parse_report"):
            raw = mod.parse_report(abs_path)
        else:
            raw = mod.parse(abs_path)
    except Exception as exc:  # noqa: BLE001
        diagnostics.append(
            _report_diagnostics.make_diagnostic("error", "parser-exception", f"{module_name} raised an exception: {exc}")
        )
        raw = [
            {
                "name": f"(parse error: {exc})",
                "type": "note",
                "parent": "",
                "signature": "",
                "docstring": "",
                "line": 0,
            }
        ]
    report: Dict[str, Any] = dict(_report_normalize.normalize_report(abs_path, raw))
    diagnostics.extend(
        _collect_parser_diagnostics(abs_path, parser_meta, report.get("defs", []))
    )
    note_defs = _report_diagnostics.diagnostic_note_defs(diagnostics)
    if note_defs:
        report["defs"] = note_defs + list(report.get("defs") or [])
    report["parser"] = parser_meta
    report["diagnostics"] = diagnostics
    report["completeness"] = _report_diagnostics.evaluate_completeness(
        abs_path, parser_meta, report.get("defs", []), diagnostics
    )
    report["path"] = posix_path
    return as_file_report(report)


def parse_file(abs_path: str) -> List[Dict[str, Any]]:
    """Parse one file and return only extracted definition entries."""
    return cast(List[Dict[str, Any]], list(parse_file_report(abs_path).get("defs") or []))
