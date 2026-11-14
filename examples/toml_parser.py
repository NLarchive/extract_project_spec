"""Minimal TOML parser example for the map_project plugin registry."""

from __future__ import annotations

import tomllib
from typing import Any, Dict, List, Mapping, Sequence, cast


def _summarize(value: Any) -> str:
    """Return a compact structural summary for one TOML value."""
    if isinstance(value, dict):
        mapping = cast(Mapping[Any, Any], value)
        keys = [str(key) for key in tuple(mapping.keys())[:5]]
        return "{" + ", ".join(keys) + "}"
    if isinstance(value, list):
        sequence = cast(Sequence[Any], value)
        return f"[{len(sequence)} items]"
    return repr(value)


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a TOML file and emit top-level key entries for the plugin example."""
    with open(file_path, "rb") as fh:
        data = tomllib.load(fh)
    entries: List[Dict[str, Any]] = []
    for index, key in enumerate(data.keys(), start=1):
        entries.append(
            {
                "name": key,
                "type": "toml-key",
                "parent": "",
                "signature": _summarize(data[key]),
                "docstring": "",
                "line": index,
            }
        )
    return entries
