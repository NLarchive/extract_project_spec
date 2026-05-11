"""
sql_parser.py
Extracts CREATE TABLE, CREATE VIEW, CREATE PROCEDURE, CREATE FUNCTION,
and CREATE INDEX statements from SQL files, along with preceding
single-line (--) comments that serve as documentation.

Returns list of dicts: name, type, parent, signature, docstring, line
  type ∈ {'table', 'view', 'procedure', 'sql-function', 'index', 'trigger'}
"""

import re
from typing import List, Dict, Any, Tuple

# ── Patterns ───────────────────────────────────────────────────────────────

_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:TEMPORARY\s+)?TABLE\s+"
            r"(?:IF\s+NOT\s+EXISTS\s+)?(?:`?(?P<schema>\w+)`?\.)?`?(?P<name>\w+)`?",
            re.IGNORECASE | re.MULTILINE,
        ),
        "table",
    ),
    (
        re.compile(
            r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:ALGORITHM\s*=\s*\w+\s+)?"
            r"VIEW\s+`?(?P<name>\w+)`?",
            re.IGNORECASE | re.MULTILINE,
        ),
        "view",
    ),
    (
        re.compile(
            r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*\S+\s+)?"
            r"PROCEDURE\s+`?(?P<name>\w+)`?\s*\((?P<params>[^)]{0,400})\)",
            re.IGNORECASE | re.MULTILINE,
        ),
        "procedure",
    ),
    (
        re.compile(
            r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*\S+\s+)?"
            r"FUNCTION\s+`?(?P<name>\w+)`?\s*\((?P<params>[^)]{0,400})\)",
            re.IGNORECASE | re.MULTILINE,
        ),
        "sql-function",
    ),
    (
        re.compile(
            r"CREATE\s+(?:UNIQUE\s+|FULLTEXT\s+|SPATIAL\s+)?INDEX\s+"
            r"`?(?P<name>\w+)`?\s+ON\s+`?(?P<table>\w+)`?",
            re.IGNORECASE | re.MULTILINE,
        ),
        "index",
    ),
    (
        re.compile(
            r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*\S+\s+)?"
            r"TRIGGER\s+`?(?P<name>\w+)`?",
            re.IGNORECASE | re.MULTILINE,
        ),
        "trigger",
    ),
]


# ── Helpers ────────────────────────────────────────────────────────────────


def _lineno(content: str, offset: int) -> int:
    """Convert a character offset into a 1-based line number.

    @param content: Full SQL source text.
    @param offset: Character offset within content.
    @returns: 1-based line number for the given offset.
    """
    return content.count("\n", 0, offset) + 1


def _preceding_comment(content: str, start: int) -> str:
    """Return the nearest SQL comment lines directly above a statement.

    @param content: Full SQL source text.
    @param start: Character offset where the SQL statement begins.
    @returns: Joined comment text from contiguous ``--`` lines above the statement.
    """
    chunk = content[:start]
    lines = chunk.splitlines()
    comment_lines: List[str] = []
    for line in reversed(lines):
        stripped = line.strip()
        if stripped.startswith("--"):
            comment_lines.insert(0, stripped.lstrip("-").strip())
        elif stripped == "" and not comment_lines:
            continue
        else:
            break
    return " ".join(comment_lines)


# ── Public API ─────────────────────────────────────────────────────────────


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a SQL file and return structural definition entries.

    @param file_path: Absolute path to the SQL file to parse.
    @returns: Ordered definition entries for tables, views, procedures, functions, indexes, and triggers.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError:
        return []

    results: List[Dict[str, Any]] = []

    for pattern, kind in _PATTERNS:
        for m in pattern.finditer(content):
            name = m.group("name")
            doc = _preceding_comment(content, m.start())
            gd = m.groupdict()
            parent = gd.get("schema") or gd.get("table") or ""
            sig = re.sub(r"\s+", " ", m.group(0).strip())
            results.append(
                {
                    "name": name,
                    "type": kind,
                    "parent": parent,
                    "signature": sig,
                    "docstring": doc,
                    "line": _lineno(content, m.start()),
                }
            )

    results.sort(key=lambda d: d["line"])
    return results
