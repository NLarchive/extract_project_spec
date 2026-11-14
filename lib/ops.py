"""Operations of map_project as the protocol shell sees them: tool name -> function(args dict) -> JSON-able result.

They call the same handlers as the HTTP API, so limits, confidence filtering and path rules are defined once (api_server.py).
The folder named by the caller is the allowed root of the call, unless MAP_PROJECT_ALLOWED_ROOT is set explicitly."""
import os
from contextlib import contextmanager
from typing import Any, Dict

import api_server

_ENV = api_server._ALLOWED_ROOT_ENV


@contextmanager
def _allowed(path: str):
    """Make the caller's folder the allowed root for the duration of one call (an explicit setting in the environment wins)."""
    if os.environ.get(_ENV):
        yield
        return
    os.environ[_ENV] = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    try:
        yield
    finally:
        os.environ.pop(_ENV, None)


def _scan(args: Dict[str, Any], **forced: Any) -> Dict[str, Any]:
    root = args["root"]
    body = {k: v for k, v in args.items() if k not in ("root", "min_confidence")}
    body.update(root=root, **forced)
    query = {"min_confidence": [str(args["min_confidence"])]} if "min_confidence" in args else {}
    with _allowed(os.path.abspath(root)):
        return api_server.scan_project_handler(query, body)


def scan(args):
    return _scan(args)


def graph(args):
    return _scan(args, include_graph=True, include_openapi=False, include_structure=False, include_exposure=False, include_file_reports=False)["graph"]


def openapi(args):
    return _scan(args, include_graph=False, include_openapi=True, include_structure=False, include_exposure=False, include_file_reports=False)["openapi"]


def parse_file(args):
    with _allowed(os.path.abspath(args["path"])):
        return api_server.parse_file_handler({}, {"path": args["path"]})


OPS = {
    "map_project__scan": scan,
    "map_project__graph": graph,
    "map_project__openapi": openapi,
    "map_project__parse_file": parse_file,
}
