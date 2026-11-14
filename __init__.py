"""Public API for map_project."""

from __future__ import annotations

from app import parse_file_report
from api_server import build_service_openapi, serve_api
from analysis.feature_exposure import build_exposure
from analysis.semantic_graph import build_openapi_31, build_semantic_graph, build_structure_json, export_graph_json
from scanner.registry import register_parser

# Public package version shared with distribution metadata and the HTTP API.
from scanner.version import VERSION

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
