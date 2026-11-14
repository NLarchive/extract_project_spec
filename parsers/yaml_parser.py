"""
yaml_parser.py
==============
Extracts top-level keys, GitHub-Actions jobs, and workflow triggers from
YAML files (.yml / .yaml).

Uses PyYAML when available; falls back to a lightweight regex-based scan
so the tool works without additional dependencies.

Returns list of dicts: name, type, parent, signature, docstring, line
  type = 'yaml-key' | 'yaml-job' | 'yaml-on'
"""

from __future__ import annotations

import re
from typing import Any, Dict, List


# Minimal regex fallback — matches un-indented "key:" lines
_TOP_KEY_RE = re.compile(r"^(\w[\w-]*)\s*:", re.MULTILINE)


# ── PyYAML path ────────────────────────────────────────────────────────────


def _summarize_yaml(value: Any) -> str:
    """Return a compact one-line description of a YAML value.

    @param value: YAML-compatible value to summarize.
    @returns: Short structural summary string for the provided value.
    """
    if isinstance(value, dict):
        keys = list(value.keys())
        sample = ", ".join(str(k) for k in keys[:5])
        more = f", +{len(keys) - 5} more" if len(keys) > 5 else ""
        return "{" + sample + more + "}"
    if isinstance(value, list):
        return f"[{len(value)} items]"
    if isinstance(value, str):
        s = value[:50]
        return f'"{s}{"..." if len(value) > 50 else ""}"'
    if value is None:
        return "null"
    return str(value)


def _parse_with_pyyaml(file_path: str) -> List[Dict[str, Any]]:
    """Parse a YAML file with PyYAML and extract top-level structural entries.

    @param file_path: Absolute path to the YAML file to parse.
    @returns: Definition entries extracted via full YAML parsing.
    """
    import yaml  # type: ignore

    class WorkflowSafeLoader(yaml.SafeLoader):
        """Use YAML 1.2 boolean spellings, keeping workflow key `on` as text."""

    WorkflowSafeLoader.yaml_implicit_resolvers = {
        key: [(tag, regex) for tag, regex in resolvers if tag != "tag:yaml.org,2002:bool"]
        for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }
    WorkflowSafeLoader.add_implicit_resolver(
        "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$", re.IGNORECASE), list("tTfF")
    )
    with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
        data = yaml.load(fh.read(300_000), Loader=WorkflowSafeLoader)

    if not isinstance(data, dict):
        return []

    results: List[Dict[str, Any]] = []

    for key, value in data.items():
        key_str = str(key)
        results.append(
            {
                "name": key_str,
                "type": "yaml-key",
                "parent": "",
                "signature": f"{key_str}: {_summarize_yaml(value)}",
                "docstring": "",
                "line": 0,
            }
        )

        # Expand GitHub Actions 'on' trigger
        if key_str == "on" and isinstance(value, (dict, list, str)):
            triggers = list(value.keys()) if isinstance(value, dict) else ([value] if isinstance(value, str) else value)
            results.append(
                {
                    "name": "triggers",
                    "type": "yaml-on",
                    "parent": "on",
                    "signature": f"on: {', '.join(str(t) for t in triggers[:8])}",
                    "docstring": "",
                    "line": 0,
                }
            )

        # Expand GitHub Actions 'jobs' block
        if key_str == "jobs" and isinstance(value, dict):
            for job_id, job_def in value.items():
                steps = (job_def or {}).get("steps", []) if isinstance(job_def, dict) else []
                job_name = (job_def or {}).get("name", "") if isinstance(job_def, dict) else ""
                results.append(
                    {
                        "name": str(job_id),
                        "type": "yaml-job",
                        "parent": "jobs",
                        "signature": f"job: {job_id} ({len(steps)} steps){(' — ' + job_name) if job_name else ''}",
                        "docstring": "",
                        "line": 0,
                    }
                )

    return results


# ── Regex fallback ─────────────────────────────────────────────────────────


def _parse_with_regex(file_path: str) -> List[Dict[str, Any]]:
    """Parse a YAML file with a lightweight top-key regex fallback.

    @param file_path: Absolute path to the YAML file to parse.
    @returns: Top-level key entries inferred without loading a YAML parser.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read(100_000)
    except OSError:
        return []

    results: List[Dict[str, Any]] = []
    seen_names = set()

    for m in _TOP_KEY_RE.finditer(content):
        name = m.group(1)
        if name in seen_names:
            continue
        seen_names.add(name)
        results.append(
            {
                "name": name,
                "type": "yaml-key",
                "parent": "",
                "signature": f"{name}:",
                "docstring": "",
                "line": content.count("\n", 0, m.start()) + 1,
            }
        )

    return results


# ── Public API ─────────────────────────────────────────────────────────────


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a YAML file with PyYAML when available, regex otherwise.

    @param file_path: Absolute path to the YAML file to parse.
    @returns: YAML definition entries extracted by the best available parser path.
    """
    try:
        return _parse_with_pyyaml(file_path)
    except ImportError:
        return _parse_with_regex(file_path)
    except Exception:
        return _parse_with_regex(file_path)
