"""Public API for extract_project_spec."""

from __future__ import annotations

from app import build_structure_json, parse_file_report, register_parser
from api_server import build_service_openapi, serve_api
from analysis.feature_exposure import build_exposure
from analysis.semantic_graph import build_semantic_graph, export_graph_json, build_openapi_31

# Public package version mirrored by the CLI and HTTP API surface.
VERSION = "0.1.0"

__all__ = [
    "VERSION",
    "build_exposure",
    "build_openapi_31",
    "build_service_openapi",
    "build_semantic_graph",
    "build_structure_json",
    "export_graph_json",
    "parse_file_report",
    "register_parser",
    "serve_api",
]
