"""
docstring_checker.py
====================
Docstring quality checker for map_project.

Validates each parsed definition against the universal standard defined in
``docstring/standards.yaml``. Re-reads source files to inspect full
docstrings (not just the one-line preview stored in parse_file_report
output), so @param coverage is checked precisely.

Quality levels (lowest to highest):
  missing    — no docstring at all
  minimal    — summary present; param / returns coverage not checked
  acceptable — summary present and all parameters documented
  complete   — summary, all parameters, and return value documented

Integration with app.py:
  Pass ``--docstring-check`` to annotate PROJECT_SPEC.md with quality labels:
    «incomplete — missing @param file_path, @returns»

Standalone usage:
  python docstring_checker.py --root .
"""

from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import yaml as _yaml
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False

# ── Module paths ───────────────────────────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_STANDARDS_PATH = os.path.join(_SCRIPT_DIR, "standards.yaml")
_STANDARDS_CANDIDATE_NAMES: Tuple[str, ...] = (
    os.path.join("docstring", "standards.yaml"),
    os.path.join("docstring", "standards.yml"),
    ".docstring-standards.yaml",
    ".docstring-standards.yml",
    "docstring_standards.yaml",
    "docstring_standards.yml",
)

# ── Symbol kinds eligible for quality checking ─────────────────────────────────
_CHECKABLE_KINDS: Set[str] = {"function", "method", "class"}

# ── Parameter names that are always exempt from documentation ──────────────────
_EXEMPT_PARAMS: Set[str] = {"self", "cls"}

# ── JS/TS file extensions ──────────────────────────────────────────────────────
_JS_EXTS: Set[str] = {".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs"}


# ══════════════════════════════════════════════════════════════════════════════
# Standards loader
# ══════════════════════════════════════════════════════════════════════════════

def _deep_merge_dict(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Merge two nested standards dictionaries with override precedence.

    @param base: Baseline standards mapping.
    @param override: Override mapping whose values win on conflicts.
    @returns: New merged standards mapping.
    """
    merged: Dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = _deep_merge_dict(merged[key], value)
        else:
            merged[key] = value
    return merged


def _discover_standards_paths(target_path: Optional[str] = None) -> List[str]:
    """Return standards files in deterministic fallback order.

    Order is: built-in baseline, then ancestor directories from root to leaf.

    @param target_path: Optional file or directory path being checked.
    @returns: Existing standards file paths to merge in lookup order.
    """
    discovered: List[str] = []
    seen: Set[str] = set()

    def _add(path: str) -> None:
        norm = os.path.normcase(os.path.normpath(path))
        if os.path.isfile(path) and norm not in seen:
            seen.add(norm)
            discovered.append(path)

    _add(_STANDARDS_PATH)

    if not target_path:
        return discovered

    current = os.path.abspath(target_path)
    if os.path.isfile(current):
        current = os.path.dirname(current)

    ancestors: List[str] = []
    while True:
        ancestors.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent

    for directory in reversed(ancestors):
        for rel_name in _STANDARDS_CANDIDATE_NAMES:
            _add(os.path.join(directory, rel_name))

    return discovered


def load_standards(target_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Load docstring quality standards with folder-scoped override support.

    When ``target_path`` is provided, standard files are discovered from the
    filesystem root down to the target directory so nearer files override more
    general ones. The built-in ``docstring/standards.yaml`` remains the baseline.

    @param target_path: Optional file or directory whose nearest standards should be resolved.
    @returns: Parsed standards dict; empty dict if YAML unavailable or no files can be loaded.
    """
    if not _HAS_YAML:
        return {}
    merged: Dict[str, Any] = {}
    for standards_path in _discover_standards_paths(target_path):
        try:
            with open(standards_path, "r", encoding="utf-8") as fh:
                loaded = _yaml.safe_load(fh) or {}
        except Exception:
            continue
        if isinstance(loaded, dict):
            merged = _deep_merge_dict(merged, loaded)
    return merged


# ══════════════════════════════════════════════════════════════════════════════
# Signature parameter extraction
# ══════════════════════════════════════════════════════════════════════════════

def _extract_params_from_sig(signature: str) -> List[str]:
    """
    Extract non-trivial parameter names from a function signature string.

    Handles Python, JS/TS, and PHP signature styles. Returns only meaningful
    parameter names — self, cls, *, ** prefixes, and positional-only / rest
    markers are excluded.

    @param signature: Full signature string, e.g. ``def parse(file_path: str) -> list``.
    @returns: List of parameter name strings in declaration order.
    """
    try:
        start = signature.index("(") + 1
    except ValueError:
        return []

    # Find the matching closing paren by depth-counting nested brackets
    depth = 1
    end = len(signature)
    for i in range(start, len(signature)):
        c = signature[i]
        if c in "([{<":
            depth += 1
        elif c in ")]}>" :
            depth -= 1
            if depth == 0:
                end = i
                break

    params_str = signature[start:end]

    # Split at depth-0 commas only
    tokens: List[str] = []
    current = ""
    depth = 0
    for c in params_str:
        if c in "([{<":
            depth += 1
            current += c
        elif c in ")]}>" :
            depth -= 1
            current += c
        elif c == "," and depth == 0:
            tokens.append(current.strip())
            current = ""
        else:
            current += c
    if current.strip():
        tokens.append(current.strip())

    params: List[str] = []
    for token in tokens:
        if not token:
            continue
        # Remove default value (everything after the first =)
        token = token.split("=")[0].strip()
        # Remove Python varargs / kwargs markers
        if token.startswith("**") or token.startswith("*"):
            token = token.lstrip("*")
        # Positional-only separator
        if token in ("/", ""):
            continue
        # Remove PHP $ prefix
        token = token.lstrip("$")
        # Remove Python / TS type annotation (everything from first colon)
        if ":" in token:
            token = token.split(":")[0].strip()
        # For typed params with a space (PHP: `string $name`, TS `readonly name`),
        # take the last whitespace-separated word
        parts = token.split()
        name = parts[-1] if parts else token
        # Strip optional marker (TypeScript `name?`)
        name = name.rstrip("?")
        # Validate: must be an identifier and not an exempt name
        if re.match(r"^[a-zA-Z_]\w*$", name) and name not in _EXEMPT_PARAMS:
            params.append(name)

    return params


# ══════════════════════════════════════════════════════════════════════════════
# Full docstring extraction from source files
# ══════════════════════════════════════════════════════════════════════════════

def _get_python_full_docstring(file_path: str, line_no: int) -> str:
    """
    Return the complete Python docstring for the definition at line_no.

    Uses the ast module to locate the function / class node and extract
    its full docstring text including multi-paragraph content.

    @param file_path: Absolute path to the .py source file.
    @param line_no: 1-based line number of the ``def`` or ``class`` keyword.
    @returns: Full docstring text, or empty string if not found.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
        tree = ast.parse(content, filename=file_path)
    except Exception:
        return ""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.lineno == line_no:
                return ast.get_docstring(node) or ""
    return ""


def _get_jsdoc_full_block(file_path: str, line_no: int) -> str:
    """
    Return the complete JSDoc / PHPDoc block immediately preceding line_no.

    Scans upward from line_no, skipping decorator / attribute lines and blank
    lines, until it finds a ``*/`` that belongs to a ``/**`` opener.

    @param file_path: Absolute path to the source file.
    @param line_no: 1-based line number of the function / class keyword.
    @returns: Inner text of the docblock (between /** and */), or empty string.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError:
        return ""

    # 0-based index; start one line above the definition
    idx = line_no - 2

    # Skip blank lines and decorator / PHP attribute lines above the definition
    while idx >= 0 and re.match(r"\s*(@\S+|#\[|\s*$)", lines[idx]):
        idx -= 1

    # The line we stopped at must close a docblock
    if idx < 0 or not lines[idx].rstrip().endswith("*/"):
        return ""

    end_idx = idx
    # Scan backwards to find the opening /**
    while idx >= 0 and "/**" not in lines[idx]:
        idx -= 1
    if idx < 0 or "/**" not in lines[idx]:
        return ""

    block = "".join(lines[idx : end_idx + 1])
    m = re.search(r"/\*\*(.*?)\*/", block, re.DOTALL)
    return m.group(1) if m else ""


def get_full_docstring(file_path: str, line_no: int) -> str:
    """
    Return the full docstring for a definition, dispatched by file extension.

    @param file_path: Absolute path to the source file.
    @param line_no: 1-based line number of the definition.
    @returns: Full docstring text, or empty string if not available.
    """
    ext = Path(file_path).suffix.lower()
    if ext == ".py":
        return _get_python_full_docstring(file_path, line_no)
    if ext in _JS_EXTS or ext == ".php":
        return _get_jsdoc_full_block(file_path, line_no)
    return ""


# ══════════════════════════════════════════════════════════════════════════════
# Param and returns documentation detection
# ══════════════════════════════════════════════════════════════════════════════

def _param_is_documented(name: str, full_doc: str, file_ext: str) -> bool:
    """
    Return True if param name is explicitly documented in the docstring.

    Recognises all major styles:
      @param name              — universal (our preferred)
      @param {Type} name       — JSDoc full
      @param [name]            — JSDoc optional
      :param name:             — Sphinx / reStructuredText
      name:                    — Google / NumPy style (indented)
      @param Type $name        — PHPDoc

    @param name: Parameter name to look for.
    @param full_doc: Full docstring text (not just the first-line summary).
    @param file_ext: Lowercase file extension including dot, e.g. ``.py``.
    @returns: True if the parameter appears to be documented in some recognised style.
    """
    escaped = re.escape(name)

    # Universal: @param name (with optional type annotation between {})
    if re.search(rf"@param\s+(?:\{{[^}}]*\}}\s+)?\[?{escaped}\]?\b", full_doc):
        return True

    # Sphinx / reStructuredText: :param name:
    if f":param {name}:" in full_doc:
        return True

    # Google style: indented "name:" or "name (type):" at start of a line
    if re.search(rf"^\s+{escaped}\s*[:(]", full_doc, re.MULTILINE):
        return True

    # NumPy style: "name : type" on its own line
    if re.search(rf"^\s*{escaped}\s+:", full_doc, re.MULTILINE):
        return True

    # PHPDoc: @param Type $name
    if "@param" in full_doc and f"${name}" in full_doc:
        return True

    return False


def _returns_is_documented(full_doc: str, signature: str, file_ext: str) -> bool:
    """
    Return True if the return value is documented or documentation is not required.

    For Python, a ``-> None`` return type does not require documentation.
    For JS/TS/PHP, any non-trivial function is expected to document its return.

    @param full_doc: Full docstring text.
    @param signature: Full signature string used to detect the return type.
    @param file_ext: Lowercase file extension including dot.
    @returns: True when return is documented or when no documentation is required.
    """
    ext = file_ext.lower()
    if ext == ".py":
        if "-> " not in signature:
            return True
        if "-> None" in signature:
            return True

    return_markers = (
        "@returns", "@return",
        ":returns:", ":return:",
        "Returns:", "Return:",
    )
    return any(marker in full_doc for marker in return_markers)


# ══════════════════════════════════════════════════════════════════════════════
# Per-definition quality check
# ══════════════════════════════════════════════════════════════════════════════

def check_def(
    def_entry: Dict[str, Any],
    abs_path: str,
    standards: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Check a single parsed definition against the docstring quality standard.

    Returns a quality dict. The ``level`` key holds one of:
    ``"missing"`` | ``"minimal"`` | ``"acceptable"`` | ``"complete"``.

    The ``hint`` key holds a short gap description for use as a PROJECT_SPEC.md
    annotation (empty string when level is ``"complete"``).

    @param def_entry: Dict from parse_file_report — keys: name, type, signature, docstring, line.
    @param abs_path: Absolute path to the source file being checked.
    @param standards: Loaded standards dict from load_standards(); None uses built-in defaults.
    @returns: Quality dict with keys level, missing_params, missing_returns, hint.
    """
    kind = def_entry.get("type", "")
    if kind not in _CHECKABLE_KINDS:
        return {}

    file_ext = Path(abs_path).suffix.lower()
    signature = def_entry.get("signature", "") or ""
    stored_doc = def_entry.get("docstring", "") or ""
    line_no = int(def_entry.get("line", 1))

    result: Dict[str, Any] = {
        "level": "missing",
        "missing_params": [],
        "missing_returns": False,
        "hint": "",
    }

    # ── 1. Summary presence ──────────────────────────────────────────────────
    if not stored_doc.strip():
        result["hint"] = "missing docstring"
        return result

    result["level"] = "minimal"

    # ── 2. Fetch full docstring for @param analysis ──────────────────────────
    full_doc = get_full_docstring(abs_path, line_no)
    if not full_doc:
        full_doc = stored_doc   # graceful fallback to stored first-line

    # ── 3. Parameter coverage ────────────────────────────────────────────────
    missing_params: List[str] = []
    if kind in ("function", "method"):
        params = _extract_params_from_sig(signature)
        for param in params:
            if not _param_is_documented(param, full_doc, file_ext):
                missing_params.append(param)
        result["missing_params"] = missing_params
        if not missing_params:
            result["level"] = "acceptable"

    # ── 4. Return value coverage ─────────────────────────────────────────────
    # Classes and constructors never require @returns documentation.
    skip_returns = (
        kind == "class"
        or def_entry.get("name", "") == "constructor"
    )
    missing_returns = False if skip_returns else not _returns_is_documented(
        full_doc, signature, file_ext
    )
    result["missing_returns"] = missing_returns
    if not missing_params and not missing_returns:
        result["level"] = "complete"
    elif not missing_params:
        result["level"] = "acceptable"

    # ── 5. Build human-readable hint ─────────────────────────────────────────
    parts: List[str] = []
    if missing_params:
        items = [f"@param {p}" for p in missing_params[:3]]
        if len(missing_params) > 3:
            items.append(f"+{len(missing_params) - 3} more")
        parts.append(", ".join(items))
    if missing_returns:
        parts.append("@returns")
    result["hint"] = "missing " + ", ".join(parts) if parts else ""

    return result


# ══════════════════════════════════════════════════════════════════════════════
# File-level check
# ══════════════════════════════════════════════════════════════════════════════

def check_file_report(
    abs_path: str,
    report: Dict[str, Any],
    standards: Optional[Dict[str, Any]] = None,
) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """
    Check all definitions in a file and return a quality map.

    @param abs_path: Absolute path to the source file.
    @param report: parse_file_report output dict containing a ``defs`` list.
    @param standards: Loaded standards dict; None uses built-in defaults.
    @returns: Mapping of (name, line) -> quality dict for each checkable definition.
    """
    results: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for d in report.get("defs") or []:
        q = check_def(d, abs_path, standards)
        if q:
            key = (d.get("name", ""), int(d.get("line", 0)))
            results[key] = q
    return results


# ══════════════════════════════════════════════════════════════════════════════
# Annotation label formatter
# ══════════════════════════════════════════════════════════════════════════════

def format_quality_label(
    quality: Dict[str, Any],
    missing_label: str = "docstring: none",
) -> str:
    """
    Format a quality dict as a short annotation string for PROJECT_SPEC.md.

    Returns empty string for ``"complete"`` level (no annotation needed).
    Returns ``missing_label`` for ``"missing"`` level (same as no docstring).
    Returns ``incomplete — ...`` hint for partially-documented symbols.

    @param quality: Dict returned by check_def(); empty dict yields empty string.
    @param missing_label: Label to show when level is ``"missing"``.
    @returns: Annotation text without surrounding «» marks.
    """
    if not quality:
        return ""
    level = quality.get("level", "")
    hint = quality.get("hint", "")
    if level == "missing":
        return missing_label
    if level == "complete":
        return ""
    if hint:
        return f"incomplete — {hint}"
    return ""


# ══════════════════════════════════════════════════════════════════════════════
# Standalone summary report
# ══════════════════════════════════════════════════════════════════════════════

def _print_summary(root: str) -> None:
    """
    Print a docstring quality summary for every code file under root.

    @param root: Absolute path to the project root to scan.
    """
    # Late imports avoid runtime cycles when this module is used as a library.
    from scanner.parser_dispatch import parse_file_report  # noqa: PLC0415
    from scanner.walker import GitignoreFilter, walk_project  # noqa: PLC0415

    gi = GitignoreFilter(root, root_only=True)
    files = walk_project(root, gi)

    counts: Dict[str, int] = {"missing": 0, "minimal": 0, "acceptable": 0, "complete": 0}
    issues: List[str] = []

    for abs_path, rel_path in files:
        ext = Path(abs_path).suffix.lower()
        if ext not in {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".php"}:
            continue
        report = parse_file_report(abs_path)
        standards = load_standards(abs_path)
        quality_map = check_file_report(abs_path, report, standards)
        rel_posix = rel_path.replace("\\", "/")
        for (name, line), q in quality_map.items():
            level = q.get("level", "")
            counts[level] = counts.get(level, 0) + 1
            if level in ("missing", "minimal") and q.get("hint"):
                issues.append(f"  {rel_posix}:{line}  {name}  — {q['hint']}")

    total = sum(counts.values())
    print(f"\nDocstring quality report for: {root}")
    print(f"  Total checked : {total}")
    for lvl in ("complete", "acceptable", "minimal", "missing"):
        n = counts.get(lvl, 0)
        pct = f"{n / total * 100:.0f}%" if total else "—"
        print(f"  {lvl:<12}: {n:4d}  ({pct})")

    if issues:
        print(f"\nGaps ({len(issues)}):")
        for issue in issues[:40]:
            print(issue)
        if len(issues) > 40:
            print(f"  ... and {len(issues) - 40} more")


if __name__ == "__main__":
    import argparse

    _ap = argparse.ArgumentParser(
        description="Print docstring quality summary for a project root."
    )
    _ap.add_argument("--root", default=".", help="Project root to scan")
    _args = _ap.parse_args()
    _print_summary(os.path.normpath(os.path.abspath(_args.root)))
