---
name: context-compiler-map-project
description: "Scan a project folder and describe its structure (files, symbols, relations, routes), as a semantic graph and an OpenAPI document. Use when the task needs a map of a project: structure, symbols, relations, routes, an API document, or outlines of non-code files."
compatibility: "Python 3.11+; needs node on PATH; packages PyYAML, tree-sitter, tree-sitter-languages; runs from a context_compiler checkout"
metadata:
  unit: map_project
  version: "0.1.0"
---

# map_project

- `python` must be 3.11 or newer.
- Needs `node` on PATH.
- Needs the packages PyYAML, tree-sitter, tree-sitter-languages.

## Call a tool

Locally, one process per call: JSON in, JSON out.

```
python main.py run <tool> --args '<json>'
```

- Quoting is easier with `--args-file args.json` or the JSON on standard input.
- Any argument `NAME` can be given as `NAME_file`, the path of a JSON file holding that document.
- A failed call prints `error: <reason>` on standard error and exits non-zero (2 bad call or unknown tool, 3 other failure).

Through MCP, one server per unit over standard input/output:

```json
{"mcpServers": {"map_project": {"command": "python", "args": ["<path to map_project>/main.py", "serve"]}}}
```

Tools are named `map_project__<operation>`. A failed call returns `isError: true`; a successful one returns the document as `structuredContent`.

## Tools

| Tool | Use it to | Required inputs |
|---|---|---|
| `map_project__scan` | Scan a folder and describe its structure: files, symbols, relations, API routes; optionally the semantic graph and an OpenAPI document. Static analysis only; nothing is executed. | `root` |
| `map_project__graph` | Scan a folder and return only its semantic graph: typed nodes and edges with evidence and a confidence grade per item. | `root` |
| `map_project__openapi` | Scan a folder and return an OpenAPI 3.1 document of the HTTP routes found in its code. | `root` |
| `map_project__parse_file` | Parse one file and return its normalized report: definitions, relations, flow and parser confidence. | `path` |

## Example

```
python main.py run map_project__scan --args '{"root":"<folder>"}'
```

The result holds: `/files_indexed` = `5`, `/project` = `"folder"`.

## Documents

Named JSON documents with a schema in `schema.json`; pass them whole (or as `NAME_file`).

- `project-graph`: returned by `map_project__graph`

## More

Every input, what each tool returns, and an example per tool: [reference.md](reference.md).
