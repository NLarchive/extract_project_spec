"""Public API for extract_project_spec."""

from __future__ import annotations

from app import build_structure_json, parse_file_report, register_parser
from analysis.feature_exposure import build_exposure
from analysis.semantic_graph import build_semantic_graph, export_graph_json, build_openapi_31

VERSION = "0.1.0"

__all__ = [
    "VERSION",
    "build_exposure",
    "build_openapi_31",
    "build_semantic_graph",
    "build_structure_json",
    "export_graph_json",
    "parse_file_report",
    "register_parser",
]
