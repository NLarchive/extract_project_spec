"""Lightweight HTTP API for extract_project_spec.

Exposes the scanner over Python's standard-library HTTP server so the
project ships a real provider API without adding a heavyweight web
framework dependency.
"""

from __future__ import annotations

import argparse
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from analysis.feature_exposure import build_exposure
from analysis.semantic_graph import build_openapi_31, build_semantic_graph, build_structure_json, export_graph_json
from scanner.parser_dispatch import parse_file_report
from scanner.report_contracts import FileReport
from scanner.walker import GitignoreFilter, walk_project


# Version string exposed by the lightweight HTTP service contract.
SERVICE_VERSION = "0.1.0"
_ALLOWED_ROOT_ENV = "EXTRACT_PROJECT_SPEC_ALLOWED_ROOT"


class RouteRegistry:
    """Register callable handlers for HTTP method and path pairs."""

    def __init__(self) -> None:
        """Initialize an empty in-memory route table."""
        self._routes: Dict[Tuple[str, str], Callable[..., Dict[str, Any]]] = {}

    def route(
        self,
        path: str,
        methods: Optional[List[str]] = None,
    ) -> Callable[[Callable[..., Dict[str, Any]]], Callable[..., Dict[str, Any]]]:
        """Register a function for one or more HTTP methods on a path.

        @param path: Exact request path to bind.
        @param methods: HTTP methods accepted by the handler.
        @returns: Decorator that records the handler in the route table.
        """
        allowed_methods = [method.upper() for method in (methods or ["GET"])]

        def decorator(func: Callable[..., Dict[str, Any]]) -> Callable[..., Dict[str, Any]]:
            for method in allowed_methods:
                self._routes[(method, path)] = func
            return func

        return decorator

    def resolve(self, method: str, path: str) -> Optional[Callable[..., Dict[str, Any]]]:
        """Return the registered handler for a method/path pair."""
        return self._routes.get((method.upper(), path))


api = RouteRegistry()


def _normalize_root(root: str) -> str:
    """Return a normalized absolute project root and validate it exists."""
    abs_root = os.path.normpath(os.path.abspath(root))
    if not os.path.isdir(abs_root):
        raise FileNotFoundError(f"Project root does not exist: {abs_root}")
    _enforce_allowed_path(abs_root)
    return abs_root


def _normalize_file_path(path: str) -> str:
    """Return a normalized absolute file path and validate it exists."""
    abs_path = os.path.normpath(os.path.abspath(path))
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"File does not exist: {abs_path}")
    _enforce_allowed_path(abs_path)
    return abs_path


def _allowed_root() -> str:
    """Return the configured allowlisted API root, or an empty string when unset."""
    configured = os.environ.get(_ALLOWED_ROOT_ENV, "").strip()
    if not configured:
        return ""
    return os.path.normpath(os.path.abspath(configured))


def _enforce_allowed_path(abs_path: str) -> None:
    """Reject paths that escape the configured API allowlist root."""
    allowed = _allowed_root()
    if not allowed:
        return
    try:
        common = os.path.commonpath([allowed, abs_path])
    except ValueError as exc:
        raise PermissionError(f"Path is outside allowed API root: {abs_path}") from exc
    if common != allowed:
        raise PermissionError(f"Path is outside allowed API root: {abs_path}")


def _collect_file_reports(root: str) -> List[FileReport]:
    """Scan a root directory and return parsed file reports."""
    gi = GitignoreFilter(root, root_only=True)
    file_reports: List[FileReport] = []
    for abs_path, rel_path in walk_project(root, gi):
        report = dict(parse_file_report(abs_path))
        report["path"] = rel_path.replace("\\", "/")
        file_reports.append(report)
    return file_reports


def _read_json_body(handler: BaseHTTPRequestHandler) -> Any:
    """Decode the request body as JSON when a payload is present."""
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return None
    raw = handler.rfile.read(length)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Request body must be valid JSON: {exc}") from exc


def _body_object(body: Any) -> Dict[str, Any]:
    """Return a JSON object body or an empty mapping."""
    if body is None:
        return {}
    if not isinstance(body, dict):
        raise ValueError("Request body must be a JSON object.")
    return body


def _parse_confidence(value: Any, default: float = 0.0) -> float:
    """Parse and clamp a confidence value to the 0.0-1.0 range."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = default
    return max(0.0, min(1.0, parsed))


def _query_min_confidence(query: Dict[str, List[str]]) -> float:
    """Return the minimum confidence requested by the query string."""
    values = query.get("min_confidence") or []
    if not values:
        return 0.0
    return _parse_confidence(values[-1], 0.0)


def _report_confidence(report: Dict[str, Any]) -> float:
    """Return the parser confidence associated with a file report."""
    parser_meta = report.get("parser") or {}
    return _parse_confidence(parser_meta.get("confidence"), 0.0)


def _filter_report_items(report: Dict[str, Any], minimum: float) -> Dict[str, Any]:
    """Filter list-valued report fields by confidence when available."""
    if minimum <= 0.0:
        return report

    filtered = dict(report)

    if "file_reports" in filtered and isinstance(filtered.get("file_reports"), list):
        filtered["file_reports"] = [
            item for item in filtered["file_reports"]
            if _parse_confidence((item.get("report") or {}).get("parser", {}).get("confidence"), 0.0) >= minimum
        ]

    exposure = filtered.get("feature_exposure")
    if isinstance(exposure, dict):
        filtered["feature_exposure"] = _filter_exposure(exposure, minimum)

    return filtered


def _filter_exposure(exposure: Dict[str, Any], minimum: float) -> Dict[str, Any]:
    """Filter exposure lists by confidence while preserving structure."""
    if minimum <= 0.0:
        return exposure

    filtered = dict(exposure)
    formats = filtered.get("formats")
    if isinstance(formats, dict):
        for direction in ("produce", "consume"):
            buckets = formats.get(direction)
            if not isinstance(buckets, dict):
                continue
            filtered_buckets: Dict[str, List[Dict[str, Any]]] = {}
            for fmt, items in buckets.items():
                kept = [item for item in items if _parse_confidence(item.get("confidence"), 0.0) >= minimum]
                if kept:
                    filtered_buckets[fmt] = kept
            formats[direction] = filtered_buckets
    for key in ("schemas", "connectors", "http_apis"):
        items = filtered.get(key)
        if isinstance(items, list):
            filtered[key] = [item for item in items if _parse_confidence(item.get("confidence"), 0.0) >= minimum]
    return filtered


def build_service_openapi() -> Dict[str, Any]:
    """Build the static OpenAPI contract for the stdlib HTTP service."""
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "extract_project_spec service API",
            "version": SERVICE_VERSION,
            "description": "HTTP wrapper around the local extractor for health checks, single-file parsing, and project scans.",
        },
        "servers": [{"url": "http://localhost:8000"}],
        "paths": {
            "/api/health": {
                "get": {
                    "operationId": "getHealth",
                    "summary": "Return service health and version information.",
                    "responses": {
                        "200": {
                            "description": "Healthy service response.",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/HealthResponse"}
                                }
                            },
                        }
                    },
                }
            },
            "/api/parse-file": {
                "post": {
                    "operationId": "parseFile",
                    "summary": "Parse a single file and return the normalized extractor report.",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ParseFileRequest"}
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "Normalized file report.",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/ParseFileResponse"}
                                }
                            },
                        }
                    },
                }
            },
            "/api/scan": {
                "post": {
                    "operationId": "scanProject",
                    "summary": "Scan a project root and return machine-friendly outputs.",
                    "parameters": [
                        {
                            "name": "min_confidence",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "number", "minimum": 0, "maximum": 1, "default": 0},
                            "description": "Hide list items whose confidence is below this threshold.",
                        }
                    ],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ScanProjectRequest"}
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "Project scan result.",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/ScanProjectResponse"}
                                }
                            },
                        }
                    },
                }
            },
            "/openapi.json": {
                "get": {
                    "operationId": "getServiceOpenapi",
                    "summary": "Return the service OpenAPI contract.",
                    "responses": {
                        "200": {
                            "description": "OpenAPI document for the service.",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object"}
                                }
                            },
                        }
                    },
                }
            },
        },
        "components": {
            "schemas": {
                "HealthResponse": {
                    "type": "object",
                    "required": ["status", "service", "version"],
                    "properties": {
                        "status": {"type": "string"},
                        "service": {"type": "string"},
                        "version": {"type": "string"},
                    },
                },
                "ParseFileRequest": {
                    "type": "object",
                    "required": ["path"],
                    "properties": {"path": {"type": "string"}},
                },
                "ParseFileResponse": {
                    "type": "object",
                    "required": ["path", "report"],
                    "properties": {
                        "path": {"type": "string"},
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        "report": {"type": "object"},
                    },
                },
                "ScanProjectRequest": {
                    "type": "object",
                    "required": ["root"],
                    "properties": {
                        "root": {"type": "string"},
                        "include_file_reports": {"type": "boolean", "default": False},
                        "include_structure": {"type": "boolean", "default": True},
                        "include_exposure": {"type": "boolean", "default": True},
                        "include_graph": {"type": "boolean", "default": False},
                        "include_openapi": {"type": "boolean", "default": False},
                    },
                },
                "ScanProjectResponse": {
                    "type": "object",
                    "required": ["project", "root", "files_indexed"],
                    "properties": {
                        "project": {"type": "string"},
                        "root": {"type": "string"},
                        "files_indexed": {"type": "integer"},
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        "file_reports": {"type": "array", "items": {"type": "object"}},
                        "structure": {"type": "object"},
                        "feature_exposure": {"type": "object"},
                        "graph": {"type": "object"},
                        "openapi": {"type": "object"},
                    },
                },
            }
        },
    }


@api.route("/api/health", methods=["GET"])
def health_handler(_query: Dict[str, List[str]], _body: Any) -> Dict[str, Any]:
    """Return a simple JSON health response for container and service checks."""
    return {"status": "ok", "service": "extract_project_spec", "version": SERVICE_VERSION}


@api.route("/api/parse-file", methods=["POST"])
def parse_file_handler(_query: Dict[str, List[str]], body: Any) -> Dict[str, Any]:
    """Parse one file and return its normalized extractor report."""
    payload = _body_object(body)
    abs_path = _normalize_file_path(str(payload.get("path") or ""))
    report = parse_file_report(abs_path)
    return {"path": abs_path, "confidence": _report_confidence(report), "report": report}


@api.route("/api/scan", methods=["POST"])
def scan_project_handler(_query: Dict[str, List[str]], body: Any) -> Dict[str, Any]:
    """Scan a root directory and return machine-friendly project outputs."""
    payload = _body_object(body)
    root = _normalize_root(str(payload.get("root") or ""))
    project_name = os.path.basename(root)
    min_confidence = _query_min_confidence(_query)
    include_file_reports = bool(payload.get("include_file_reports", False))
    include_structure = bool(payload.get("include_structure", True))
    include_exposure = bool(payload.get("include_exposure", True))
    include_graph = bool(payload.get("include_graph", False))
    include_openapi = bool(payload.get("include_openapi", False))

    file_reports = _collect_file_reports(root)
    filtered_reports = [
        report
        for report in file_reports
        if _report_confidence(report) >= min_confidence
    ]
    response_confidence = min((_report_confidence(report) for report in filtered_reports), default=1.0)
    response: Dict[str, Any] = {
        "project": project_name,
        "root": root,
        "files_indexed": len(file_reports),
        "confidence": round(response_confidence, 4),
    }
    if include_file_reports:
        response["file_reports"] = [
            {"path": str(report.get("path") or ""), "report": report}
            for report in filtered_reports
        ]
    if include_structure:
        response["structure"] = build_structure_json(filtered_reports, project_name=project_name)
    if include_exposure:
        response["feature_exposure"] = _filter_exposure(build_exposure(root, filtered_reports, project_name), min_confidence)
    if include_graph or include_openapi:
        graph = build_semantic_graph(filtered_reports, root=root)
        if include_graph:
            response["graph"] = export_graph_json(graph, project_name=project_name)
        if include_openapi:
            response["openapi"] = build_openapi_31(graph, project_name=project_name)
    return response


@api.route("/openapi.json", methods=["GET"])
def openapi_handler(_query: Dict[str, List[str]], _body: Any) -> Dict[str, Any]:
    """Return the OpenAPI contract for the stdlib service layer."""
    return build_service_openapi()


class ApiRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler that dispatches JSON routes from the registry."""

    server_version = "extract_project_spec-api/0.1"

    def do_GET(self) -> None:  # noqa: N802
        """Handle GET requests using the registered route table."""
        self._dispatch()

    def do_POST(self) -> None:  # noqa: N802
        """Handle POST requests using the registered route table."""
        self._dispatch()

    def do_OPTIONS(self) -> None:  # noqa: N802
        """Handle CORS preflight for browser-based local tooling."""
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_common_headers()
        self.end_headers()

    def _dispatch(self) -> None:
        """Route one HTTP request, execute handler logic, and serialize JSON errors."""
        parsed = urlparse(self.path)
        handler = api.resolve(self.command, parsed.path)
        if handler is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "route-not-found", "path": parsed.path})
            return

        try:
            body = _read_json_body(self) if self.command in {"POST", "PUT", "PATCH"} else None
            payload = handler(parse_qs(parsed.query), body)
            self._send_json(HTTPStatus.OK, payload)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "bad-request", "message": str(exc)})
        except PermissionError as exc:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "forbidden", "message": str(exc)})
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not-found", "message": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal-error", "message": str(exc)})

    def _send_common_headers(self) -> None:
        """Write shared CORS and JSON response headers for all API responses."""
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send_json(self, status: HTTPStatus, payload: Dict[str, Any]) -> None:
        """Send a JSON payload with the given HTTP status and content-length header."""
        raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_common_headers()
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def serve_api(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the stdlib HTTP API server and block until interrupted."""
    server = ThreadingHTTPServer((host, port), ApiRequestHandler)
    print(f"extract_project_spec API listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main() -> None:
    """Parse CLI arguments and launch the HTTP API server."""
    parser = argparse.ArgumentParser(description="Serve extract_project_spec over HTTP.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for the HTTP API.")
    parser.add_argument("--port", default=8000, type=int, help="Bind port for the HTTP API.")
    args = parser.parse_args()
    serve_api(host=args.host, port=args.port)


if __name__ == "__main__":
    main()