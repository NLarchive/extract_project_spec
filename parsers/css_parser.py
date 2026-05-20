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

try:
    from tree_sitter_languages import get_parser

    _TS_CSS_PARSER = get_parser("css")
except Exception:  # pragma: no cover - optional dependency
    _TS_CSS_PARSER = None


def capability_status() -> Dict[str, Any]:
    """Report runtime parser capability and fallback status."""
    if _TS_CSS_PARSER is None:
        return {
            "warning": True,
            "code": "css-tree-sitter-fallback",
            "message": "Tree-sitter CSS backend is unavailable; CSS extraction is running in regex fallback mode.",
            "mode": "regex-fallback",
        }
    return {
        "warning": False,
        "code": "css-tree-sitter-active",
        "message": "Tree-sitter CSS backend is active.",
        "mode": "tree-sitter",
    }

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


def _node_text(content: str, node: Any) -> str:
    """Return source text covered by one Tree-sitter node."""
    return content[node.start_byte: node.end_byte]


def _walk(node: Any):
    """Yield one Tree-sitter node and all descendants."""
    yield node
    for child in node.children:
        yield from _walk(child)


def _parse_with_tree_sitter(content: str) -> List[Dict[str, Any]]:
    """Parse CSS selectors and variables using Tree-sitter when available."""
    if _TS_CSS_PARSER is None:
        return []

    try:
        tree = _TS_CSS_PARSER.parse(content.encode("utf-8"))
    except Exception:
        return []

    root = tree.root_node
    results: List[Dict[str, Any]] = []
    seen_selectors: Set[str] = set()
    seen_vars: Set[str] = set()

    for node in _walk(root):
        node_type = node.type

        # Selector extraction from rule-like nodes.
        if "rule" in node_type and node.child_count > 0:
            head = _node_text(content, node).split("{", 1)[0].strip()
            if head and not head.startswith("@"):
                for selector in [part.strip() for part in head.split(",") if part.strip()]:
                    if selector in seen_selectors or _SKIP_SELECTORS.match(selector):
                        continue
                    seen_selectors.add(selector)
                    results.append(
                        {
                            "name": selector,
                            "type": "selector",
                            "parent": "",
                            "signature": selector,
                            "docstring": "",
                            "line": node.start_point[0] + 1,
                        }
                    )

        # CSS variable extraction from declarations.
        if "declaration" in node_type:
            decl = _node_text(content, node)
            match = re.match(r"\s*(--[\w-]+)\s*:", decl)
            if not match:
                continue
            var_name = match.group(1)
            if var_name in seen_vars:
                continue
            seen_vars.add(var_name)
            results.append(
                {
                    "name": var_name,
                    "type": "css-variable",
                    "parent": ":root",
                    "signature": var_name,
                    "docstring": "",
                    "line": node.start_point[0] + 1,
                }
            )

    return results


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
    ext = file_path.lower().rsplit(".", 1)[-1] if "." in file_path else ""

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

    # Tree-sitter CSS extraction runs for plain CSS files and falls back silently.
    if ext == "css":
        results.extend(_parse_with_tree_sitter(content))

    # Regex fallback remains for SCSS/SASS and for CSS when Tree-sitter yields no entries.
    has_selector = any(item.get("type") == "selector" for item in results)
    if ext in {"scss", "sass"} or not has_selector:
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

    has_css_var = any(item.get("type") == "css-variable" for item in results)
    if ext in {"scss", "sass"} or not has_css_var:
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

    deduped: List[Dict[str, Any]] = []
    seen_keys: Set[str] = set()
    for item in results:
        key = f"{item.get('type')}::{item.get('parent')}::{item.get('name')}"
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(item)

    deduped.sort(key=lambda d: d["line"])
    return deduped
