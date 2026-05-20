"""
php_parser.py
Extracts classes, interfaces, traits, methods, functions, and constants
from PHP source files using regex-based scanning. Recovers PHPDoc blocks
(/** ... */) as docstrings. Handles PHP 8 attributes (#[Attr]) between
a docblock and its target definition.

Returns list of dicts: name, type, parent, signature, docstring, line
  type ∈ {'class', 'interface', 'trait', 'method', 'function', 'constant'}
"""

import re
from typing import List, Dict, Any, Tuple

try:
    from tree_sitter_languages import get_parser

    _TS_PHP_PARSER = get_parser("php")
except Exception:  # pragma: no cover - optional dependency
    _TS_PHP_PARSER = None


def capability_status() -> Dict[str, Any]:
    """Report runtime parser capability and fallback status."""
    if _TS_PHP_PARSER is None:
        return {
            "warning": True,
            "code": "php-tree-sitter-fallback",
            "message": "Tree-sitter PHP backend is unavailable; PHP extraction is running in regex fallback mode.",
            "mode": "regex-fallback",
        }
    return {
        "warning": False,
        "code": "php-tree-sitter-active",
        "message": "Tree-sitter PHP backend is active.",
        "mode": "tree-sitter",
    }

# ── Compiled patterns ──────────────────────────────────────────────────────

_PHPDOC_RE = re.compile(r"/\*\*(.*?)\*/", re.DOTALL)

_CLASS_HEADER_RE = re.compile(
    r"(?:(?:abstract|final|readonly)\s+)*"
    r"(?P<kind>class|interface|trait|enum)\s+"
    r"(?P<name>\w+)"
    r"(?:\s+extends\s+[\w\\]+)?"
    r"(?:\s+implements\s+[\w\\,\s]+)?"
    r"\s*\{",
    re.MULTILINE,
)

# Matches methods AND top-level functions; visibility prefix is the indicator
_FUNCTION_RE = re.compile(
    r"(?P<prefix>(?:(?:public|protected|private|static|abstract|final|readonly)\s+)+)?"
    r"function\s+&?(?P<name>\w+)\s*"
    r"\((?P<params>[^)]{0,400})\)"
    r"(?:\s*:\s*(?P<ret>\??\s*[\w\\|]+))?",
    re.MULTILINE,
)

_CONST_DECL_RE = re.compile(
    r"(?:(?:public|protected|private)\s+)?const\s+(?P<name>\w+)\s*=",
    re.MULTILINE,
)

_DEFINE_RE = re.compile(r"""\bdefine\s*\(\s*['"](?P<name>\w+)['"]\s*,""")

_TS_CLASS_TYPE_MAP = {
    "class_declaration": "class",
    "interface_declaration": "interface",
    "trait_declaration": "trait",
    "enum_declaration": "enum",
}


def _node_text(content: str, node: Any) -> str:
    """Return source text covered by one Tree-sitter node."""
    return content[node.start_byte: node.end_byte]


def _node_name(content: str, node: Any) -> str:
    """Return the canonical name field text for one syntax node."""
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return ""
    return _node_text(content, name_node).strip()


def _compact_signature(signature: str, limit: int = 220) -> str:
    """Collapse whitespace and trim overly-long signature text."""
    collapsed = re.sub(r"\s+", " ", signature.strip())
    if len(collapsed) <= limit:
        return collapsed
    return f"{collapsed[: limit - 1]}..."


def _walk(node: Any):
    """Yield one Tree-sitter node and all descendants."""
    yield node
    for child in node.children:
        yield from _walk(child)


# ── Helpers ────────────────────────────────────────────────────────────────


def _lineno(content: str, offset: int) -> int:
    """Convert a character offset into a 1-based line number.

    @param content: Full PHP source text.
    @param offset: Character offset within content.
    @returns: 1-based line number for the given offset.
    """
    return content.count("\n", 0, offset) + 1


def _phpdoc_summary(raw: str) -> str:
    """Return the first paragraph before any PHPDoc tag.

    @param raw: Inner text captured from a PHPDoc block.
    @returns: First narrative paragraph collapsed to a single string.
    """
    lines: List[str] = []
    for raw_line in raw.splitlines():
        line = raw_line.strip().lstrip("*").lstrip("/").strip()
        if line.startswith("@") or (not line and lines):
            break
        if line:
            lines.append(line)
    return " ".join(lines)


def _preceding_doc(content: str, start: int) -> str:
    """Return PHPDoc summary for the /** */ block immediately before *start*.

    Allows only whitespace and PHP 8 attribute annotations (#[...]) between
    the closing */ and the definition keyword.

    @param content: Full PHP source text.
    @param start: Character offset where the target symbol begins.
    @returns: PHPDoc summary text, or an empty string when no adjacent block exists.
    """
    chunk = content[:start]
    last_m = None
    for last_m in _PHPDOC_RE.finditer(chunk):
        pass
    if last_m is None:
        return ""
    between = chunk[last_m.end() :]
    # Strip whitespace and PHP8 #[Attribute(...)] lines
    cleaned = re.sub(r"\s+", "", between)
    cleaned = re.sub(r"#\[[^\]]*\]", "", cleaned)
    if cleaned:
        return ""
    return _phpdoc_summary(last_m.group(1))


def _build_class_ranges(content: str) -> List[Tuple[str, int, int]]:
    """Return class body ranges by brace counting.

    Uses a lightweight brace counter (doesn't parse strings/comments, which
    is sufficient for typical PHP class layouts).

    @param content: Full PHP source text.
    @returns: Tuples of class name, start offset, and end offset for each class body.
    """
    ranges: List[Tuple[str, int, int]] = []
    for m in _CLASS_HEADER_RE.finditer(content):
        depth = 0
        pos = m.end() - 1  # the '{' at the end of the header match
        while pos < len(content):
            c = content[pos]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    ranges.append((m.group("name"), m.start(), pos + 1))
                    break
            pos += 1
    return ranges


def _class_at(ranges: List[Tuple[str, int, int]], pos: int) -> str:
    """Return the innermost class name whose block contains *pos*.

    @param ranges: Class boundary tuples produced by _build_class_ranges().
    @param pos: Character offset to test against the class ranges.
    @returns: Enclosing class name, or an empty string when not inside a class.
    """
    result = ""
    for name, start, end in ranges:
        if start < pos < end:
            result = name
    return result


def _clean_params(params: str) -> str:
    """Collapse internal whitespace in a PHP parameter list.

    @param params: Raw parameter text captured from a function signature.
    @returns: Single-spaced, trimmed parameter string.
    """
    return re.sub(r"\s+", " ", params.strip())


def _parse_with_tree_sitter(content: str) -> List[Dict[str, Any]]:
    """Parse PHP symbols using Tree-sitter when available."""
    if _TS_PHP_PARSER is None:
        return []

    try:
        tree = _TS_PHP_PARSER.parse(content.encode("utf-8"))
    except Exception:
        return []

    results: List[Dict[str, Any]] = []
    class_stack: List[str] = []

    def visit(node: Any) -> None:
        node_type = node.type
        pushed = False

        if node_type in _TS_CLASS_TYPE_MAP:
            name = _node_name(content, node)
            if name:
                class_stack.append(name)
                pushed = True
                results.append(
                    {
                        "name": name,
                        "type": _TS_CLASS_TYPE_MAP[node_type],
                        "parent": "",
                        "signature": _compact_signature(_node_text(content, node).split("{", 1)[0]),
                        "docstring": _preceding_doc(content, node.start_byte),
                        "line": node.start_point[0] + 1,
                    }
                )

        if node_type in {"method_declaration", "function_definition"}:
            name = _node_name(content, node)
            if name:
                parent = class_stack[-1] if (node_type == "method_declaration" and class_stack) else ""
                sig = _compact_signature(_node_text(content, node).split("{", 1)[0].rstrip(";"))
                results.append(
                    {
                        "name": name,
                        "type": "method" if parent else "function",
                        "parent": parent,
                        "signature": sig,
                        "docstring": _preceding_doc(content, node.start_byte),
                        "line": node.start_point[0] + 1,
                    }
                )

        for child in node.children:
            visit(child)

        if pushed:
            class_stack.pop()

    visit(tree.root_node)
    return results


def _parse_with_regex(content: str) -> List[Dict[str, Any]]:
    """Parse PHP symbols with the legacy regex implementation."""
    results: List[Dict[str, Any]] = []
    class_ranges = _build_class_ranges(content)

    # ── Classes / interfaces / traits / enums ──────────────────────────────
    for m in _CLASS_HEADER_RE.finditer(content):
        doc = _preceding_doc(content, m.start())
        sig = re.sub(r"\s+", " ", m.group(0).rstrip("{").strip())
        results.append(
            {
                "name": m.group("name"),
                "type": m.group("kind"),
                "parent": "",
                "signature": sig,
                "docstring": doc,
                "line": _lineno(content, m.start()),
            }
        )

    # ── Functions and methods ──────────────────────────────────────────────
    for m in _FUNCTION_RE.finditer(content):
        prefix = (m.group("prefix") or "").strip()
        name = m.group("name")
        params = _clean_params(m.group("params"))
        ret = (m.group("ret") or "").strip()
        parent = _class_at(class_ranges, m.start())
        doc = _preceding_doc(content, m.start())

        sig_parts: List[str] = []
        if prefix:
            sig_parts.append(prefix)
        sig_parts.append(f"function {name}({params})")
        if ret:
            sig_parts.append(f": {ret}")

        results.append(
            {
                "name": name,
                "type": "method" if parent else "function",
                "parent": parent,
                "signature": " ".join(sig_parts),
                "docstring": doc,
                "line": _lineno(content, m.start()),
            }
        )

    return results


# ── Public API ─────────────────────────────────────────────────────────────


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a PHP file and return structured definition entries.

    @param file_path: Absolute path to the PHP file to parse.
    @returns: Ordered definition entries for classes, methods, functions, and constants.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError:
        return []

    results = _parse_with_tree_sitter(content)
    if not results:
        results = _parse_with_regex(content)

    class_ranges = _build_class_ranges(content)

    # ── Constants ─────────────────────────────────────────────────────────
    for m in _CONST_DECL_RE.finditer(content):
        parent = _class_at(class_ranges, m.start())
        results.append(
            {
                "name": m.group("name"),
                "type": "constant",
                "parent": parent,
                "signature": m.group(0).rstrip("=").strip(),
                "docstring": _preceding_doc(content, m.start()),
                "line": _lineno(content, m.start()),
            }
        )

    for m in _DEFINE_RE.finditer(content):
        results.append(
            {
                "name": m.group("name"),
                "type": "constant",
                "parent": "",
                "signature": f"define('{m.group('name')}', ...)",
                "docstring": _preceding_doc(content, m.start()),
                "line": _lineno(content, m.start()),
            }
        )

    deduped: List[Dict[str, Any]] = []
    seen_keys = set()
    for item in sorted(results, key=lambda d: d["line"]):
        key = (item.get("type"), item.get("parent"), item.get("name"), item.get("line"))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(item)
    return deduped
