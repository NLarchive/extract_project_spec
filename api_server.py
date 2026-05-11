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

import app
from analysis.feature_exposure import build_exposure
from analysis.semantic_graph import build_openapi_31, build_semantic_graph, export_graph_json


SERVICE_VERSION = "0.1.0"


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
    return abs_root


def _normalize_file_path(path: str) -> str:
    """Return a normalized absolute file path and validate it exists."""
    abs_path = os.path.normpath(os.path.abspath(path))
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"File does not exist: {abs_path}")
    return abs_path


def _collect_file_reports(root: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Scan a root directory and return parsed file reports."""
    gi = app.GitignoreFilter(root, root_only=True)
    file_reports: List[Tuple[str, Dict[str, Any]]] = []
    for abs_path, rel_path in app.walk_project(root, gi):
        file_reports.append((rel_path, app.parse_file_report(abs_path)))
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
    return {"path": abs_path, "report": app.parse_file_report(abs_path)}


@api.route("/api/scan", methods=["POST"])
def scan_project_handler(_query: Dict[str, List[str]], body: Any) -> Dict[str, Any]:
    """Scan a root directory and return machine-friendly project outputs."""
    payload = _body_object(body)
    root = _normalize_root(str(payload.get("root") or ""))
    project_name = os.path.basename(root)
    include_file_reports = bool(payload.get("include_file_reports", False))
    include_structure = bool(payload.get("include_structure", True))
    include_exposure = bool(payload.get("include_exposure", True))
    include_graph = bool(payload.get("include_graph", False))
    include_openapi = bool(payload.get("include_openapi", False))

    file_reports = _collect_file_reports(root)
    response: Dict[str, Any] = {
        "project": project_name,
        "root": root,
        "files_indexed": len(file_reports),
    }
    if include_file_reports:
        response["file_reports"] = [
            {"path": rel_path, "report": report}
            for rel_path, report in file_reports
        ]
    if include_structure:
        response["structure"] = app.build_structure_json(file_reports, project_name=project_name)
    if include_exposure:
        response["feature_exposure"] = build_exposure(root, file_reports, project_name)
    if include_graph or include_openapi:
        graph = build_semantic_graph(file_reports, root=root)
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
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not-found", "message": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal-error", "message": str(exc)})

    def _send_common_headers(self) -> None:
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send_json(self, status: HTTPStatus, payload: Dict[str, Any]) -> None:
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