# map_project: how to use it

> Generated from `schema.json`, `manifest.json` and `tests/unit.json` by `python -m orchestrator skills`. Edit those, not this file.

Scan a project folder and describe its structure (files, symbols, relations, routes), as a semantic graph and an OpenAPI document.

- Version 0.1.0, Python >=3.11; transports: cli, mcp, http.
- Tools: 4, named `map_project__<operation>`. Every tool takes one JSON object and returns one JSON object.
- Imports no other unit: it works with nothing but its own folder and PyYAML, tree-sitter, tree-sitter-languages.

## Calling it

### Locally, with no server

From the unit's folder, one process per call; the result is JSON on standard output.

```
python main.py describe                          # the tools and their input schemas
python main.py run <tool> --args '<json>'          # one call
python main.py run <tool> --args-file args.json    # arguments from a file (easier on Windows quoting)
python main.py run <tool> < args.json              # or on standard input
```

Any argument `NAME` may instead be given as `NAME_file`, the path of a JSON file holding that document (large documents travel by file).
A failed call prints `error: <reason>` on standard error and exits non-zero (2 for a bad call or unknown tool, 3 for other failures).

From Python, inside the unit's folder (no process, same result):

```python
from lib._prims.shell import call
from lib.ops import OPS
call(OPS, "map_project__scan", {...})
```

### Through MCP

The unit is an MCP server over standard input/output; it speaks `initialize`, `tools/list` and `tools/call`.

```json
{
  "mcpServers": {
    "map_project": {
      "command": "python",
      "args": [
        "<path to map_project>/main.py",
        "serve"
      ]
    }
  }
}
```

`tools/list` returns exactly the tools below with the same input schemas. A successful `tools/call` gives the document as `structuredContent` (and as JSON text) with `isError: false`; a tool that fails gives `isError: true` with the reason as text; an unknown tool name is a protocol error.

This unit also serves HTTP; see `README.md`.

## Tools

| Tool | What it does |
|---|---|
| `map_project__scan` | Scan a folder and describe its structure: files, symbols, relations, API routes; optionally the semantic graph and an OpenAPI document. Static analysis only; nothing is executed. |
| `map_project__graph` | Scan a folder and return only its semantic graph: typed nodes and edges with evidence and a confidence grade per item. |
| `map_project__openapi` | Scan a folder and return an OpenAPI 3.1 document of the HTTP routes found in its code. |
| `map_project__parse_file` | Parse one file and return its normalized report: definitions, relations, flow and parser confidence. |

### `map_project__scan`

Scan a folder and describe its structure: files, symbols, relations, API routes; optionally the semantic graph and an OpenAPI document. Static analysis only; nothing is executed.

| Input | Type | Required | Meaning |
|---|---|---|---|
| `root` | string | yes | folder to scan |
| `max_files` | integer | no | stop after this many files (default 10000) |
| `max_total_bytes` | integer | no | stop after this many bytes of source (default 3 GB) |
| `min_confidence` | number | no | drop files parsed below this confidence (0 to 1) |
| `include_structure` | boolean | no | folder/file/symbol structure (default true) |
| `include_exposure` | boolean | no | data formats, schemas and connectors found (default true) |
| `include_graph` | boolean | no | semantic graph with typed nodes and edges (default false) |
| `include_openapi` | boolean | no | OpenAPI 3.1 document of the routes found (default false) |
| `include_file_reports` | boolean | no | the raw per-file report (default false) |

Returns an object.

Always present: `project`, `root`, `files_indexed`, `confidence`.

Example:

```
python main.py run map_project__scan --args '{"root":"<folder>"}'
```

Through MCP (`tools/call`):

```json
{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "map_project__scan", "arguments": {"root": "<folder>"}}}
```

The result holds: `/files_indexed` = `5`, `/project` = `"folder"`.

### `map_project__graph`

Scan a folder and return only its semantic graph: typed nodes and edges with evidence and a confidence grade per item.

| Input | Type | Required | Meaning |
|---|---|---|---|
| `root` | string | yes | folder to scan |
| `max_files` | integer | no | stop after this many files (default 10000) |
| `max_total_bytes` | integer | no | stop after this many bytes of source (default 3 GB) |
| `min_confidence` | number | no | drop files parsed below this confidence (0 to 1) |

Returns a `project-graph` document.

Always present: `schema_version`, `project`, `meta`, `nodes`, `edges`.

Example:

```
python main.py run map_project__graph --args '{"root":"<folder>"}'
```

Through MCP (`tools/call`):

```json
{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "map_project__graph", "arguments": {"root": "<folder>"}}}
```

The result holds: `/project` = `"folder"`.

### `map_project__openapi`

Scan a folder and return an OpenAPI 3.1 document of the HTTP routes found in its code.

| Input | Type | Required | Meaning |
|---|---|---|---|
| `root` | string | yes | folder to scan |
| `max_files` | integer | no | stop after this many files (default 10000) |
| `max_total_bytes` | integer | no | stop after this many bytes of source (default 3 GB) |
| `min_confidence` | number | no | drop files parsed below this confidence (0 to 1) |

Returns an object.

Always present: `openapi`.

Example:

```
python main.py run map_project__openapi --args '{"root":"<folder>"}'
```

Through MCP (`tools/call`):

```json
{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "map_project__openapi", "arguments": {"root": "<folder>"}}}
```

The result holds: `/openapi` = `"3.1.0"`.

### `map_project__parse_file`

Parse one file and return its normalized report: definitions, relations, flow and parser confidence.

| Input | Type | Required | Meaning |
|---|---|---|---|
| `path` | string | yes | file to parse |

Returns an object.

Always present: `path`, `confidence`, `report`.

Example:

```
python main.py run map_project__parse_file --args '{"path":"<folder>/calc.py"}'
```

Through MCP (`tools/call`):

```json
{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "map_project__parse_file", "arguments": {"path": "<folder>/calc.py"}}}
```

The result holds: `/confidence` = `0.88`.

## Documents exchanged

Each named document has a JSON Schema in the `contracts` of `schema.json`; the unit that owns a contract is the only place it is changed.

- `project-graph`: returned by `map_project__graph`
