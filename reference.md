# map_project: reference

Version 0.1.0; transports: cli, mcp, http. Every tool takes one JSON object and returns one JSON object. How to call and when to use it: [SKILL.md](SKILL.md).

Commands below run from the unit's folder.

This unit also serves HTTP; see `README.md`.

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


> Generated from `schema.json`, `manifest.json` and `tests/unit.json` by `python -m orchestrator skills`. Edit those, not this file.
