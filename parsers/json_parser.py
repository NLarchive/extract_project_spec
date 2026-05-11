"""
json_parser.py
==============
Extracts top-level keys and structure summary from JSON files.

Returns list of dicts: name, type, parent, signature, docstring, line
  type = 'json-key' | 'json-array'
"""

from __future__ import annotations

import json
from typing import Any, Dict, List


def _summarize(value: Any) -> str:
    """Return a compact one-line description of a JSON value.

    @param value: JSON-compatible value to summarize.
    @returns: Short structural summary string for the provided value.
    """
    if isinstance(value, dict):
        keys = list(value.keys())
        sample = ", ".join(keys[:5])
        more = f", +{len(keys) - 5} more" if len(keys) > 5 else ""
        return "{" + sample + more + "}"
    if isinstance(value, list):
        return f"[{len(value)} items]"
    if isinstance(value, str):
        s = value[:60]
        return f'"{s}{"..." if len(value) > 60 else ""}"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    return str(value)


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a JSON file and return top-level structural entries.

    @param file_path: Absolute path to the JSON file to parse.
    @returns: Top-level key entries, or a root-array entry when the document is a list.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            # Cap read at 500 KB to avoid stalling on huge data files
            raw = fh.read(500_000)
        data = json.loads(raw)
    except Exception:
        return []

    results: List[Dict[str, Any]] = []

    if isinstance(data, dict):
        for key, value in data.items():
            results.append(
                {
                    "name": str(key),
                    "type": "json-key",
                    "parent": "",
                    "signature": f"{key}: {_summarize(value)}",
                    "docstring": "",
                    "line": 0,
                }
            )
    elif isinstance(data, list):
        results.append(
            {
                "name": "(root array)",
                "type": "json-array",
                "parent": "",
                "signature": f"[{len(data)} items]",
                "docstring": "",
                "line": 0,
            }
        )

    return results
