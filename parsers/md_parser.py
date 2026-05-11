"""
md_parser.py
Extracts YAML front-matter fields and ATX/setext heading structure
(H1–H4) from Markdown files.

Returns list of dicts: name, type, parent, signature, docstring, line
  type ∈ {'frontmatter', 'heading-1', 'heading-2', 'heading-3', 'heading-4'}
"""

import re
from typing import List, Dict, Any, Set, Tuple

# ── Patterns ───────────────────────────────────────────────────────────────

_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---", re.DOTALL)
_FM_FIELD_RE = re.compile(r"^([\w-]+)\s*:\s*(.+)$", re.MULTILINE)

_ATX_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)(?:\s+#+)?\s*$", re.MULTILINE)

_SETEXT_H1_RE = re.compile(r"^(?!-+$)(.+)\n={3,}\s*$", re.MULTILINE)
_SETEXT_H2_RE = re.compile(r"^(?!-+$)(.+)\n-{3,}\s*$", re.MULTILINE)

_LEVEL_MAP = {1: "heading-1", 2: "heading-2", 3: "heading-3", 4: "heading-4"}


# ── Helpers ────────────────────────────────────────────────────────────────


def _lineno(content: str, offset: int) -> int:
    """Convert a character offset into a 1-based line number.

    @param content: Full Markdown source text.
    @param offset: Character offset within content.
    @returns: 1-based line number for the given offset.
    """
    return content.count("\n", 0, offset) + 1


# ── Public API ─────────────────────────────────────────────────────────────


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a Markdown file and return heading and front-matter entries.

    @param file_path: Absolute path to the Markdown file to parse.
    @returns: Ordered definition entries for front matter and headings.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError:
        return []

    results: List[Dict[str, Any]] = []

    # ── YAML front matter ─────────────────────────────────────────────────
    fm_m = _FRONTMATTER_RE.match(content)
    if fm_m:
        fields: Dict[str, str] = {}
        for m in _FM_FIELD_RE.finditer(fm_m.group(1)):
            fields[m.group(1)] = m.group(2).strip().strip("\"'")
        if fields:
            title = fields.get("title") or fields.get("name") or ""
            desc = (
                fields.get("description")
                or fields.get("excerpt")
                or fields.get("summary")
                or ""
            )
            summary = (title + (" — " + desc if desc else "")).strip()
            sig_fields = ", ".join(
                f"{k}: {v}" for k, v in list(fields.items())[:5]
            )
            results.append(
                {
                    "name": "front-matter",
                    "type": "frontmatter",
                    "parent": "",
                    "signature": f"---  {sig_fields}",
                    "docstring": summary[:200],
                    "line": 1,
                }
            )

    # ── ATX headings: ## Title ────────────────────────────────────────────
    for m in _ATX_HEADING_RE.finditer(content):
        level = len(m.group(1))
        text = m.group(2).strip()
        results.append(
            {
                "name": text[:120],
                "type": _LEVEL_MAP.get(level, "heading"),
                "parent": "",
                "signature": m.group(0).rstrip(),
                "docstring": "",
                "line": _lineno(content, m.start()),
            }
        )

    # ── Setext headings ────────────────────────────────────────────────────
    for m in _SETEXT_H1_RE.finditer(content):
        text = m.group(1).strip()
        if text:
            results.append(
                {
                    "name": text[:120],
                    "type": "heading-1",
                    "parent": "",
                    "signature": text,
                    "docstring": "",
                    "line": _lineno(content, m.start()),
                }
            )

    for m in _SETEXT_H2_RE.finditer(content):
        text = m.group(1).strip()
        if text:
            results.append(
                {
                    "name": text[:120],
                    "type": "heading-2",
                    "parent": "",
                    "signature": text,
                    "docstring": "",
                    "line": _lineno(content, m.start()),
                }
            )

    # Sort and deduplicate
    results.sort(key=lambda d: d["line"])
    seen: Set[Tuple[int, str]] = set()
    deduped: List[Dict[str, Any]] = []
    for r in results:
        key = (r["line"], r["name"])
        if key not in seen:
            seen.add(key)
            deduped.append(r)

    return deduped
