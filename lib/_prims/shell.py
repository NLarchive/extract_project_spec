"""Unit shell: the single definition of how every unit speaks.  COPIED (never imported) into each unit as lib/_prims/shell.py.

A unit exposes operations named  <unit>__<op>  (valid MCP tool name and valid OpenAI function name).  Its schema.json lists them as
{name, description, inputSchema, outputSchema} - exactly an MCP `tools/list` entry and, with `parameters`=inputSchema, an OpenAI function.

  python main.py describe              print the tool list (MCP tools/list payload)
  python main.py schema                print the whole schema.json
  python main.py run <tool> [--args JSON | --args-file FILE]    call one operation, print the JSON result (stdin when no args given)
  python main.py serve                 native MCP server over stdio (JSON-RPC 2.0, newline-delimited)
Any argument NAME may be given as NAME_file = path of a JSON file (large documents travel by file in CLI use).
Exit codes: 0 ok, 3 tool error (stderr has `error[code]: message`)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

PROTOCOL_VERSION = "2024-11-05"
SHELL_COMMANDS = ("describe", "schema", "run", "serve")


def load_schema(schema_path: Path) -> Dict[str, Any]:
    return json.loads(Path(schema_path).read_text(encoding="utf-8"))


def tool_list(schema: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [{k: t[k] for k in ("name", "description", "inputSchema", "outputSchema") if k in t} for t in schema["tools"]]


def expand_files(args: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(args)
    for key in [k for k in args if k.endswith("_file")]:
        base = key[: -len("_file")]
        if base not in out:
            out[base] = json.loads(Path(args[key]).read_text(encoding="utf-8"))
        del out[key]
    return out


def call(ops: Dict[str, Callable[[Dict[str, Any]], Any]], name: str, args: Optional[Dict[str, Any]]) -> Any:
    if name not in ops:
        raise KeyError(f"unknown tool: {name}")
    return ops[name](expand_files(args or {}))


def _error_text(exc: BaseException) -> str:
    code = getattr(exc, "code", None)
    return f"error[{code}]: {exc}" if code else f"error: {exc}"


def serve(ops: Dict[str, Callable], schema: Dict[str, Any], stdin=None, stdout=None) -> int:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout

    def send(msg: Dict[str, Any]) -> None:
        stdout.write(json.dumps(msg, separators=(",", ":"), ensure_ascii=False) + "\n")
        stdout.flush()

    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        rid, method, params = req.get("id"), req.get("method"), req.get("params") or {}
        if rid is None:  # notification: no reply
            continue
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION), "capabilities": {"tools": {}},
                "serverInfo": {"name": schema["name"], "version": schema.get("version", "0")}}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": rid, "result": {}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": rid, "result": {"tools": tool_list(schema)}})
        elif method == "tools/call":
            try:
                result = call(ops, params.get("name", ""), params.get("arguments"))
                send({"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": json.dumps(result, separators=(",", ":"), ensure_ascii=False)}],
                    "structuredContent": result, "isError": False}})
            except KeyError as exc:
                send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(exc.args[0])}})
            except Exception as exc:  # tool failures are results, not protocol errors
                send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": _error_text(exc)}], "isError": True}})
        else:
            send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}})
    return 0


def dispatch(argv: List[str], ops: Dict[str, Callable], schema_path: Path) -> int:
    """Handle describe/schema/run/serve. Returns the exit code."""
    schema = load_schema(schema_path)
    cmd = argv[0]
    if cmd == "describe":
        sys.stdout.write(json.dumps({"tools": tool_list(schema)}, indent=2, ensure_ascii=False) + "\n")
        return 0
    if cmd == "schema":
        sys.stdout.write(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
        return 0
    if cmd == "serve":
        return serve(ops, schema)
    if cmd == "run":
        if len(argv) < 2:
            sys.stderr.write("usage: run <tool> [--args JSON | --args-file FILE]\n")
            return 2
        raw: Optional[str] = None
        if "--args" in argv:
            raw = argv[argv.index("--args") + 1]
        elif "--args-file" in argv:
            raw = Path(argv[argv.index("--args-file") + 1]).read_text(encoding="utf-8")
        elif not sys.stdin.isatty():
            raw = sys.stdin.read() or None
        try:
            result = call(ops, argv[1], json.loads(raw) if raw else {})
        except KeyError as exc:
            sys.stderr.write(f"error: {exc.args[0]}\n")
            return 2
        except Exception as exc:
            sys.stderr.write(_error_text(exc) + "\n")
            return getattr(exc, "exit_code", 3)
        sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        return 0
    return 2
