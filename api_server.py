"""Lightweight HTTP API for map_project.

Exposes the scanner over Python's standard-library HTTP server so the
project ships a real provider API without adding a heavyweight web
framework dependency.
"""

from __future__ import annotations

import argparse
import json
import os
import ipaddress
import importlib.resources
from pathlib import Path
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from analysis.feature_exposure import build_exposure
from analysis.semantic_graph import build_openapi_31, build_semantic_graph, build_structure_json, export_graph_json
from scanner.parser_dispatch import parse_file_report, parse_file_reports
from scanner.report_contracts import FileReport
from scanner.report_normalize import is_test_rel_path
from scanner.registry import ext_map_ref
from scanner.walker import GitignoreFilter, walk_project
from scanner.version import VERSION as SERVICE_VERSION


_ALLOWED_ROOT_ENV = "MAP_PROJECT_ALLOWED_ROOT"
_MAX_BODY_BYTES = 1024 * 1024
_MAX_SCAN_FILES = 10000
_MAX_SCAN_BYTES = 3_000_000_000
_MAX_RESPONSE_BYTES = 32_000_000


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
    """Return the real path of the configured root, defaulting to the working directory."""
    configured = os.environ.get(_ALLOWED_ROOT_ENV, "").strip()
    return os.path.normcase(os.path.realpath(configured or os.getcwd()))


def _enforce_allowed_path(abs_path: str) -> None:
    """Reject paths that escape the configured API allowlist root."""
    allowed = _allowed_root()
    abs_path = os.path.normcase(os.path.realpath(abs_path))
    try:
        common = os.path.commonpath([allowed, abs_path])
    except ValueError as exc:
        raise PermissionError(f"Path is outside allowed API root: {abs_path}") from exc
    if common != allowed:
        raise PermissionError(f"Path is outside allowed API root: {abs_path}")


def _collect_file_reports(root: str, *, max_files: int = _MAX_SCAN_FILES,
                          max_total_bytes: int = _MAX_SCAN_BYTES) -> List[FileReport]:
    """Scan a root directory and return parsed file reports within server limits."""
    gi = GitignoreFilter(root, root_only=True)
    file_reports: List[FileReport] = []
    files = walk_project(root, gi, max_files=max_files, max_total_bytes=max_total_bytes,
                         validate_path=_enforce_allowed_path)
    for abs_path, _ in files:
        _enforce_allowed_path(abs_path)
    reports = parse_file_reports([path for path, _ in files])
    for (abs_path, rel_path), parsed in zip(files, reports):
        report = dict(parsed)
        report["path"] = rel_path.replace("\\", "/")
        if is_test_rel_path(report["path"]):
            report["flow"] = []
        file_reports.append(report)
    return file_reports


def _read_json_body(handler: BaseHTTPRequestHandler) -> Any:
    """Decode the request body as JSON when a payload is present."""
    if handler.headers.get("Transfer-Encoding"):
        raise ValueError("Transfer-Encoding is not supported.")
    length = int(handler.headers.get("Content-Length") or 0)
    if length < 0 or length > _MAX_BODY_BYTES:
        raise ValueError(f"Content-Length must be between 0 and {_MAX_BODY_BYTES} bytes.")
    if length <= 0:
        return None
    raw = handler.rfile.read(length)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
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
        formats = dict(formats)
        filtered["formats"] = formats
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


def _published_graph_schema() -> Dict[str, Any]:
    """Load the same graph schema in a checkout or installed distribution."""
    local = Path(__file__).with_name("graph.schema.json")
    if local.is_file():
        return json.loads(local.read_text(encoding="utf-8"))
    resource = importlib.resources.files("map_project").joinpath("graph.schema.json")
    return json.loads(resource.read_text(encoding="utf-8"))


def build_service_openapi() -> Dict[str, Any]:
    """Build the static OpenAPI contract for the stdlib HTTP service."""
    contract = {
        "openapi": "3.1.0",
        "info": {
            "title": "map_project service API",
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
                        "max_files": {"type": "integer", "minimum": 1, "maximum": _MAX_SCAN_FILES, "default": _MAX_SCAN_FILES},
                        "max_total_bytes": {"type": "integer", "minimum": 1, "maximum": _MAX_SCAN_BYTES, "default": _MAX_SCAN_BYTES},
                        "max_response_bytes": {"type": "integer", "minimum": 1, "maximum": _MAX_RESPONSE_BYTES, "default": _MAX_RESPONSE_BYTES},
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
    contract["components"]["schemas"]["SemanticGraph"] = _published_graph_schema()
    for route, operation, summary, schema in (
        ("/api/graph", "exportGraph", "Export the semantic graph for a project", {"$ref": "#/components/schemas/SemanticGraph"}),
        ("/api/openapi", "exportProjectOpenAPI", "Export the project's generated OpenAPI document", {"type": "object"}),
    ):
        contract["paths"][route] = {"post": {
            "operationId": operation, "summary": summary,
            "parameters": [{"name": "min_confidence", "in": "query", "schema": {"type": "number", "minimum": 0, "maximum": 1}}],
            "requestBody": {"required": True, "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ScanProjectRequest"}}}},
            "responses": {"200": {"description": "Generated project export.", "content": {"application/json": {"schema": schema}}}},
        }}
    for path in ("/api/parse-file", "/api/scan", "/api/graph", "/api/openapi"):
        responses = contract["paths"][path]["post"]["responses"]
        for code, description in (("400", "Invalid request or resource limit exceeded."),
                                  ("403", "Path is outside the allowed root."),
                                  ("404", "Path does not exist."),
                                  ("500", "Internal service error.")):
            responses[code] = {"description": description}
    return contract


@api.route("/api/health", methods=["GET"])
def health_handler(_query: Dict[str, List[str]], _body: Any) -> Dict[str, Any]:
    """Return a simple JSON health response for container and service checks."""
    return {"status": "ok", "service": "map_project", "version": SERVICE_VERSION}


@api.route("/api/parse-file", methods=["POST"])
def parse_file_handler(_query: Dict[str, List[str]], body: Any) -> Dict[str, Any]:
    """Parse one file and return its normalized extractor report."""
    payload = _body_object(body)
    abs_path = _normalize_file_path(str(payload.get("path") or ""))
    if os.path.splitext(abs_path)[1].lower() not in ext_map_ref():
        raise ValueError("No parser is registered for this file extension.")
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

    def scan_limit(name: str, ceiling: int) -> int:
        value = payload.get(name, ceiling)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= ceiling:
            raise ValueError(f"{name} must be an integer between 1 and {ceiling}.")
        return value

    max_response_bytes = scan_limit("max_response_bytes", _MAX_RESPONSE_BYTES)
    file_reports = _collect_file_reports(root, max_files=scan_limit("max_files", _MAX_SCAN_FILES),
                                         max_total_bytes=scan_limit("max_total_bytes", _MAX_SCAN_BYTES))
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
    if len(json.dumps(response, indent=2, ensure_ascii=False).encode("utf-8")) > max_response_bytes:
        raise ValueError(f"Scan response exceeds the {max_response_bytes} byte limit.")
    return response


@api.route("/api/graph", methods=["POST"])
def graph_export_handler(query: Dict[str, List[str]], body: Any) -> Dict[str, Any]:
    """Return the filtered, schema-versioned semantic graph for one root."""
    payload = dict(_body_object(body))
    payload.update(include_graph=True, include_openapi=False, include_structure=False,
                   include_exposure=False, include_file_reports=False)
    return scan_project_handler(query, payload)["graph"]


@api.route("/api/openapi", methods=["POST"])
def project_openapi_handler(query: Dict[str, List[str]], body: Any) -> Dict[str, Any]:
    """Return generated project OpenAPI, distinct from the service contract."""
    payload = dict(_body_object(body))
    payload.update(include_graph=False, include_openapi=True, include_structure=False,
                   include_exposure=False, include_file_reports=False)
    return scan_project_handler(query, payload)["openapi"]


@api.route("/openapi.json", methods=["GET"])
def openapi_handler(_query: Dict[str, List[str]], _body: Any) -> Dict[str, Any]:
    """Return the OpenAPI contract for the stdlib service layer."""
    return build_service_openapi()


class ApiRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler that dispatches JSON routes from the registry."""

    server_version = "map_project-api/0.1"

    def setup(self) -> None:
        """Bound the time spent waiting for an HTTP client to send data."""
        super().setup()
        self.connection.settimeout(15)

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
        origin = self.headers.get("Origin")
        allowed = {item.strip() for item in os.environ.get("MAP_PROJECT_CORS_ORIGINS", "").split(",") if item.strip()}
        if origin and origin in allowed:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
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


def _is_loopback(host: str) -> bool:
    """Return whether a bind address is explicitly loopback."""
    try:
        return host.lower() == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def serve_api(host: str = "127.0.0.1", port: int = 8000, *, allow_remote: bool = False) -> None:
    """Start the stdlib HTTP API server and block until interrupted."""
    if not _is_loopback(host) and not allow_remote:
        raise ValueError("non-loopback binding requires allow_remote=True")
    server = ThreadingHTTPServer((host, port), ApiRequestHandler)
    print(f"map_project API listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main() -> None:
    """Parse CLI arguments and launch the HTTP API server."""
    parser = argparse.ArgumentParser(description="Serve map_project over HTTP.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for the HTTP API.")
    parser.add_argument("--port", default=8000, type=int, help="Bind port for the HTTP API.")
    parser.add_argument("--allow-remote", action="store_true", help="Explicitly allow a non-loopback bind address.")
    args = parser.parse_args()
    if not _is_loopback(args.host) and not args.allow_remote:
        parser.error("non-loopback binding requires --allow-remote")
    serve_api(host=args.host, port=args.port, allow_remote=args.allow_remote)


if __name__ == "__main__":
    main()
