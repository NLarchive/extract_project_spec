"""
css_parser.py
Extracts named sections (from /* === ... === */ or /* --- ... --- */ banners),
CSS custom properties from :root, SCSS mixins/functions, and key top-level
selectors from CSS / SCSS / SASS files.

Returns list of dicts: name, type, parent, signature, docstring, line
  type ∈ {'section', 'css-variable', 'mixin', 'css-function', 'selector'}
"""

import re
from typing import List, Dict, Any, Set

# ── Patterns ───────────────────────────────────────────────────────────────

# Section banner comments: /* === Title === */ or /* --- Title --- */ or /* Title */
_SECTION_RE = re.compile(
    r"/\*\s*(?:=+|-+)?\s*(?P<title>[A-Za-z][\w\s/,:()&-]{2,60}?)\s*(?:=+|-+)?\s*\*/",
    re.MULTILINE,
)

# CSS custom properties (only inside :root or other rule bodies)
_CSS_VAR_RE = re.compile(r"(?P<name>--[\w-]+)\s*:", re.MULTILINE)

# :root block
_ROOT_BLOCK_RE = re.compile(r":root\s*\{([^}]*)\}", re.DOTALL)

# SCSS @mixin
_MIXIN_RE = re.compile(
    r"@mixin\s+(?P<name>[\w-]+)\s*(?:\((?P<params>[^)]{0,200})\))?", re.MULTILINE
)

# SCSS @function
_FUNC_RE = re.compile(
    r"@function\s+(?P<name>[\w-]+)\s*\((?P<params>[^)]{0,200})\)", re.MULTILINE
)

# SCSS @include (for documenting usage of mixins)
_INCLUDE_RE = re.compile(r"@include\s+(?P<name>[\w-]+)", re.MULTILINE)

# Top-level (non-nested) selectors — heuristic: lines NOT starting with spaces/tabs
_TOP_SELECTOR_RE = re.compile(
    r"^(?P<sel>[.#]?[\w-][^\n{]{0,80})\s*\{",
    re.MULTILINE,
)

# Selectors to skip — too generic or are at-rules
_SKIP_SELECTORS = re.compile(
    r"^(@|html|body|\*|:root|[0-9]|from|to|@keyframes|@media|@supports|@layer|@font)",
    re.IGNORECASE,
)


def _lineno(content: str, offset: int) -> int:
    """Convert a byte offset into a 1-based line number.

    @param content: Full CSS source text.
    @param offset: Character offset within content.
    @returns: 1-based line number for the given offset.
    """
    return content.count("\n", 0, offset) + 1


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a CSS or SCSS file and return structured definition entries.

    @param file_path: Absolute path to the CSS, SCSS, or SASS file to parse.
    @returns: Ordered definition entries for sections, variables, mixins, functions, and selectors.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError:
        return []

    results: List[Dict[str, Any]] = []

    # ── Named section banners ──────────────────────────────────────────────
    seen_titles: Set[str] = set()
    for m in _SECTION_RE.finditer(content):
        title = m.group("title").strip()
        # Filter out auto-generated property-value comment noise
        if len(title) < 3 or re.search(r"[{};:#]", title):
            continue
        if title.lower() in seen_titles:
            continue
        seen_titles.add(title.lower())
        results.append(
            {
                "name": title,
                "type": "section",
                "parent": "",
                "signature": m.group(0).strip(),
                "docstring": "",
                "line": _lineno(content, m.start()),
            }
        )

    # ── :root CSS custom properties ────────────────────────────────────────
    for root_m in _ROOT_BLOCK_RE.finditer(content):
        body = root_m.group(1)
        body_start = root_m.start(1)
        for m in _CSS_VAR_RE.finditer(body):
            results.append(
                {
                    "name": m.group("name"),
                    "type": "css-variable",
                    "parent": ":root",
                    "signature": m.group("name"),
                    "docstring": "",
                    "line": _lineno(content, body_start + m.start()),
                }
            )

    # ── SCSS mixins ────────────────────────────────────────────────────────
    for m in _MIXIN_RE.finditer(content):
        params = (m.group("params") or "").strip()
        results.append(
            {
                "name": m.group("name"),
                "type": "mixin",
                "parent": "",
                "signature": f"@mixin {m.group('name')}({params})",
                "docstring": "",
                "line": _lineno(content, m.start()),
            }
        )

    # ── SCSS functions ─────────────────────────────────────────────────────
    for m in _FUNC_RE.finditer(content):
        params = (m.group("params") or "").strip()
        results.append(
            {
                "name": m.group("name"),
                "type": "css-function",
                "parent": "",
                "signature": f"@function {m.group('name')}({params})",
                "docstring": "",
                "line": _lineno(content, m.start()),
            }
        )

    # ── Top-level CSS/SCSS selectors ───────────────────────────────────────
    seen_selectors: Set[str] = set()
    for m in _TOP_SELECTOR_RE.finditer(content):
        selector = m.group("sel").strip()
        if not selector or _SKIP_SELECTORS.match(selector):
            continue
        if selector in seen_selectors:
            continue
        seen_selectors.add(selector)
        results.append(
            {
                "name": selector,
                "type": "selector",
                "parent": "",
                "signature": selector,
                "docstring": "",
                "line": _lineno(content, m.start()),
            }
        )

    results.sort(key=lambda d: d["line"])
    return results
