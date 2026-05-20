"""
java_parser.py
==============
Extracts package declarations, classes, methods, and constants from Java files.

Returns list of dicts: name, type, parent, signature, docstring, line.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

_PACKAGE_RE = re.compile(r"^\s*package\s+([A-Za-z_][\w.]*)\s*;", re.MULTILINE)
_CLASS_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|protected\s+|abstract\s+|final\s+|sealed\s+|non-sealed\s+|static\s+)*"
    r"(class|interface|enum|record)\s+([A-Za-z_][\w]*)",
    re.MULTILINE,
)
_METHOD_RE = re.compile(
    r"^\s*(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?(?:native\s+)?"
    r"[A-Za-z_$][\w$<>\[\]]*\s+([A-Za-z_$][\w$]*)\s*\(([^)]*)\)\s*(?:throws\s+[^{;]+)?\{",
    re.MULTILINE,
)
_CONST_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|protected\s+)?(?:static\s+)?(?:final\s+)?[A-Za-z_$][\w$<>\[\]]*\s+([A-Z][A-Z0-9_]*)\s*=",
    re.MULTILINE,
)
_JAVADOC_RE = re.compile(r"/\*\*(.*?)\*/", re.DOTALL)


def _lineno(content: str, offset: int) -> int:
    """Convert character offset into a 1-based line number.

    @param content: Full file content.
    @param offset: Character offset to convert.
    @returns: 1-based line number.
    """
    return content.count("\n", 0, offset) + 1


def _javadoc_summary(raw: str) -> str:
    """Return the first narrative sentence from a JavaDoc block body.

    @param raw: Raw JavaDoc block text.
    @returns: One-line summary text.
    """
    body = raw.strip()
    if body.startswith("/**"):
        body = body[3:]
    if body.endswith("*/"):
        body = body[:-2]
    lines: List[str] = []
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("*"):
            stripped = stripped[1:].strip()
        if not stripped or stripped.startswith("@"):
            continue
        lines.append(stripped)
    return " ".join(lines)[:200]


def _preceding_javadoc(content: str, start: int) -> str:
    """Return JavaDoc summary for the nearest block immediately above start.

    @param content: Full source text.
    @param start: Symbol start offset.
    @returns: Summary string when a neighboring JavaDoc block is found.
    """
    prefix = content[:start]
    match = None
    for m in _JAVADOC_RE.finditer(prefix):
        match = m
    if not match:
        return ""
    tail = prefix[match.end():]
    tail_lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    if any(not ln.startswith("@") for ln in tail_lines):
        return ""
    return _javadoc_summary(match.group(0))


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a Java source file and return structural definition entries.

    @param file_path: Absolute path to the .java file.
    @returns: List of normalized extracted definitions.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read(600_000)
    except Exception:
        return []

    entries: List[Dict[str, Any]] = []

    for m in _PACKAGE_RE.finditer(content):
        package_name = m.group(1)
        entries.append(
            {
                "name": package_name,
                "type": "namespace",
                "parent": "",
                "signature": f"package {package_name}",
                "docstring": "",
                "line": _lineno(content, m.start()),
            }
        )

    for m in _CLASS_RE.finditer(content):
        kind = m.group(1)
        name = m.group(2)
        entries.append(
            {
                "name": name,
                "type": "class",
                "parent": "",
                "signature": f"{kind} {name}",
                "docstring": _preceding_javadoc(content, m.start()),
                "line": _lineno(content, m.start()),
            }
        )

    for m in _METHOD_RE.finditer(content):
        name = m.group(1)
        params = " ".join(m.group(2).split())
        entries.append(
            {
                "name": name,
                "type": "method",
                "parent": "",
                "signature": f"{name}({params})",
                "docstring": _preceding_javadoc(content, m.start()),
                "line": _lineno(content, m.start()),
            }
        )

    for m in _CONST_RE.finditer(content):
        name = m.group(1)
        entries.append(
            {
                "name": name,
                "type": "constant",
                "parent": "",
                "signature": f"{name} = ...",
                "docstring": _preceding_javadoc(content, m.start()),
                "line": _lineno(content, m.start()),
            }
        )

    return entries
