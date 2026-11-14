"""Shared runtime contracts for normalized parser reports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, NotRequired, Optional, TypedDict, cast


class DefEntry(TypedDict):
    """One normalized definition entry emitted by a parser."""

    name: str
    type: str
    parent: str
    signature: str
    docstring: str
    line: int
    start_line: NotRequired[Optional[int]]
    end_line: NotRequired[Optional[int]]
    nested: NotRequired[bool]


class RelationEntry(TypedDict):
    """One import/asset relation extracted from a file."""

    kind: str
    target: str


class FlowEntry(TypedDict):
    """One inferred flow stage and its representative symbols."""

    stage: str
    signals: List[str]


class ApiEntry(TypedDict):
    """One detected API endpoint entry."""

    method: str
    path: str
    kind: str


class CallEntry(TypedDict, total=False):
    """One parser-emitted call-site entry."""

    callee: str
    line: int
    fn: str
    inside: str
    column: int
    parent: str
    evidence: str
    dynamic: bool


class DiagnosticEntry(TypedDict):
    """One surfaced parser diagnostic message."""

    level: Literal["error", "warning", "info"]
    code: str
    message: str


class CompletenessEntry(TypedDict):
    """Completeness gate result for one parsed file."""

    status: str
    criteria: List[str]
    notes: List[str]


class ParserMeta(TypedDict, total=False):
    """Parser metadata attached to a normalized file report."""

    module_name: str
    source: str
    family: str
    format_class: str
    format_detail: str
    parser_mode: str
    trust_level: str
    confidence: float
    confidence_source: str
    confidence_label: str
    benchmark_sample_size: int
    benchmark_date: str | None
    benchmark_warnings: List[str]


class FileReport(TypedDict):
    """Canonical normalized payload returned by parse_file_report."""

    path: str
    defs: List[DefEntry]
    file_summary: str
    relations: List[RelationEntry]
    flow: List[FlowEntry]
    apis: List[ApiEntry]
    calls: List[CallEntry]
    parser: ParserMeta
    diagnostics: List[DiagnosticEntry]
    completeness: CompletenessEntry


@dataclass
class SectionBundle:
    """Pre-assembled rendering payload passed to all report renderers."""

    project_name: str
    generated_at: str
    root: str
    folder_lines: List[str]
    file_reports: List[FileReport]
    parser_trust_lines: List[str]
    relation_lines: List[str]
    flow_lines: List[str]
    api_lines: List[str]
    exposure_lines: List[str] | None = None
    task_lines: List[str] | None = None
    benchmark_lines: List[str] | None = None


def empty_file_report() -> FileReport:
    """Return an empty normalized file report payload."""

    return {
        "path": "",
        "defs": [],
        "file_summary": "",
        "relations": [],
        "flow": [],
        "apis": [],
        "calls": [],
        "parser": {},
        "diagnostics": [],
        "completeness": {
            "status": "not-applicable",
            "criteria": [],
            "notes": [],
        },
    }


def as_file_report(value: Dict[str, Any]) -> FileReport:
    """Return a typed view over an already-normalized report dictionary."""

    return cast(FileReport, value)
