"""
ipynb_parser.py
===============
Extracts structural notebook entries from Jupyter .ipynb files.

Returns list of dicts: name, type, parent, signature, docstring, line
Types include: notebook-metadata, notebook-code-cell, notebook-markdown-cell,
heading-1..heading-6, function, class, constant.
"""

from __future__ import annotations

import ast
import json
import re
from typing import Any, Dict, List, cast

_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")


def _summary(text: str) -> str:
    """Return a short one-line summary from text.

    @param text: Raw text to summarize.
    @returns: Compact single-line summary capped at 160 chars.
    """
    compact = " ".join(text.split())
    return compact[:160]


def _parse_python_defs(code: str, line: int) -> List[Dict[str, Any]]:
    """Extract top-level Python symbols from one notebook code cell.

    @param code: Python source code from one notebook cell.
    @param line: Synthetic line number to attach to extracted entries.
    @returns: Parsed symbol entries found in the cell.
    """
    try:
        tree = ast.parse(code)
    except Exception:
        return []

    defs: List[Dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            defs.append(
                {
                    "name": node.name,
                    "type": "class",
                    "parent": "",
                    "signature": f"class {node.name}",
                    "docstring": ast.get_docstring(node) or "",
                    "line": line,
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs.append(
                {
                    "name": node.name,
                    "type": "function",
                    "parent": "",
                    "signature": f"def {node.name}(...)" if isinstance(node, ast.FunctionDef) else f"async def {node.name}(...)",
                    "docstring": ast.get_docstring(node) or "",
                    "line": line,
                }
            )
        elif isinstance(node, ast.Assign):
            if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id.isupper():
                defs.append(
                    {
                        "name": node.targets[0].id,
                        "type": "constant",
                        "parent": "",
                        "signature": f"{node.targets[0].id} = ...",
                        "docstring": "",
                        "line": line,
                    }
                )
    return defs


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a Jupyter notebook and return normalized structural entries.

    @param file_path: Absolute path to a .ipynb file.
    @returns: Notebook metadata, cell summaries, markdown headings, and Python defs.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            loaded = json.load(fh)
    except Exception:
        return []

    payload: Dict[str, Any] = cast(Dict[str, Any], loaded) if isinstance(loaded, dict) else {}

    entries: List[Dict[str, Any]] = []

    metadata_raw = payload.get("metadata", {})
    metadata: Dict[str, Any] = cast(Dict[str, Any], metadata_raw) if isinstance(metadata_raw, dict) else {}
    kernel_name = ""
    kernelspec_raw = metadata.get("kernelspec", {})
    kernelspec: Dict[str, Any] = cast(Dict[str, Any], kernelspec_raw) if isinstance(kernelspec_raw, dict) else {}
    if kernelspec:
        kernel_name = str(kernelspec.get("name", "") or "")

    cells_raw = payload.get("cells", [])
    cells: List[Any] = cast(List[Any], cells_raw if isinstance(cells_raw, list) else [])
    entries.append(
        {
            "name": "notebook",
            "type": "notebook-metadata",
            "parent": "",
            "signature": f"cells={len(cells)}; kernel={kernel_name or 'unknown'}",
            "docstring": "Jupyter notebook metadata",
            "line": 1,
        }
    )

    for idx, cell in enumerate(cells, start=1):
        if not isinstance(cell, dict):
            continue
        cell_map = cast(Dict[str, Any], cell)
        cell_type = str(cell_map.get("cell_type", "") or "")
        source_raw: Any = cell_map.get("source", [])
        if isinstance(source_raw, list):
            parts = cast(List[Any], source_raw)
            source_text = "".join(str(part) for part in parts)
        else:
            source_text = str(source_raw)
        source_summary = _summary(source_text)

        if cell_type == "markdown":
            entries.append(
                {
                    "name": f"markdown-cell-{idx}",
                    "type": "notebook-markdown-cell",
                    "parent": "",
                    "signature": source_summary,
                    "docstring": "Markdown notebook cell",
                    "line": idx,
                }
            )
            for line_text in source_text.splitlines():
                m = _HEADING_RE.match(line_text)
                if not m:
                    continue
                level = len(m.group(1))
                heading = m.group(2).strip()
                entries.append(
                    {
                        "name": heading,
                        "type": f"heading-{level}",
                        "parent": "",
                        "signature": line_text.strip(),
                        "docstring": "",
                        "line": idx,
                    }
                )
        elif cell_type == "code":
            entries.append(
                {
                    "name": f"code-cell-{idx}",
                    "type": "notebook-code-cell",
                    "parent": "",
                    "signature": source_summary,
                    "docstring": "Code notebook cell",
                    "line": idx,
                }
            )
            entries.extend(_parse_python_defs(source_text, idx))

    return entries
