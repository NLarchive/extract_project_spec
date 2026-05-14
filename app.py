"""
app.py
======
Walks the web project, respects .gitignore rules, dispatches each file to
the appropriate language parser (PHP, JS/TS, Python, CSS/SCSS, HTML, SQL,
Markdown), and writes a Markdown specification document showing:

  • File and directory listing
  • Per-file: classes / functions / methods with docstrings / signatures

Usage
-----
    python extract_project_spec.py [--root ROOT] [--output OUTPUT]
                                   [--no-tree] [--max-depth N]

Options
-------
    --root ROOT        Project root (default: current working directory, or the
                                         nearest git root above it when available).
                                         Parent .gitignore files are loaded automatically;
                                         nested .gitignore files are picked up during the walk.
    --output OUTPUT    Output file (default: <root>/PROJECT_SPEC.md)
  --no-tree          Skip the directory tree section
  --max-depth N      Max directory depth for the tree (default: 6, 0=unlimited)
"""

from __future__ import annotations

import argparse
import ast
import datetime
import fnmatch
import html
import io
import importlib
import json
import os
import re
import subprocess
import sys
import tokenize
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

import analysis.api_surface as api_parser
import analysis.feature_exposure as feature_exposure
try:
    import docstring.docstring_checker as _docstring_checker
    _HAS_DOCSTRING_CHECKER = True
except ImportError:  # pragma: no cover
    _HAS_DOCSTRING_CHECKER = False

# ── Resolve the parsers directory ──────────────────────────────────────────
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PARSERS_DIR = os.path.join(_SCRIPT_DIR, "parsers")
_ANALYSIS_DIR = os.path.join(_SCRIPT_DIR, "analysis")
for _p in (_PARSERS_DIR, _ANALYSIS_DIR, _SCRIPT_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Declarative parser registry ────────────────────────────────────────────
_EXT_MAP: Dict[str, str] = {}
_PARSER_SPECS: Dict[str, Dict[str, Any]] = {}


def register_parser(
    extensions: List[str],
    module_name: str,
    spec: Dict[str, Any],
) -> None:
    """Register a parser module and the file extensions it handles.

    @param extensions: File extensions that should dispatch to this parser.
    @param module_name: Importable parser module name.
    @param spec: Parser metadata used for trust, classification, and reporting.
    """
    normalized_exts = sorted({ext.lower() for ext in extensions})
    for ext in normalized_exts:
        _EXT_MAP[ext] = module_name
    _PARSER_SPECS[module_name] = {**spec, "extensions": normalized_exts}


register_parser(
    [".py"],
    "python_parser",
    {
        "source": "parsers/python_parser.py",
        "family": "code",
        "format_class": "script",
        "format_detail": "python",
        "parser_mode": "ast",
        "trust_level": "high",
        "confidence": 0.97,
        "summary": "AST-backed parser with full signature, constant, and docstring extraction.",
    },
)
register_parser(
    [".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx"],
    "js_parser",
    {
        "source": "parsers/js_parser.py",
        "family": "code",
        "format_class": "script",
        "format_detail": "javascript-typescript",
        "parser_mode": "babel-ast",
        "trust_level": "high",
        "confidence": 0.88,
        "summary": "AST-backed JS/TS parser powered by Babel syntax analysis with support for modern class fields, optional chaining, and nested destructuring.",
    },
)
register_parser(
    [".php"],
    "php_parser",
    {
        "source": "parsers/php_parser.py",
        "family": "code",
        "format_class": "script",
        "format_detail": "php",
        "parser_mode": "tree-sitter+regex",
        "trust_level": "moderate",
        "confidence": 0.78,
        "summary": "Tree-sitter-first PHP parser with regex fallback for broad compatibility.",
    },
)
register_parser(
    [".sql"],
    "sql_parser",
    {
        "source": "parsers/sql_parser.py",
        "family": "data",
        "format_class": "schema",
        "format_detail": "sql",
        "parser_mode": "regex",
        "trust_level": "moderate",
        "confidence": 0.64,
        "summary": "Statement-pattern parser for SQL DDL with reliable named object capture on conventional syntax.",
    },
)
register_parser(
    [".css", ".scss", ".sass"],
    "css_parser",
    {
        "source": "parsers/css_parser.py",
        "family": "markup",
        "format_class": "stylesheet",
        "format_detail": "css-scss",
        "parser_mode": "tree-sitter+regex",
        "trust_level": "moderate",
        "confidence": 0.76,
        "summary": "Tree-sitter-first CSS parser with regex fallback for SCSS/SASS-specific constructs.",
    },
)
register_parser(
    [".yml", ".yaml"],
    "yaml_parser",
    {
        "source": "parsers/yaml_parser.py",
        "family": "data",
        "format_class": "config",
        "format_detail": "yaml",
        "parser_mode": "pyyaml",
        "trust_level": "high",
        "confidence": 0.88,
        "summary": "Structured YAML parser when PyYAML is installed, with regex fallback kept for portability.",
    },
)
register_parser(
    [".json"],
    "json_parser",
    {
        "source": "parsers/json_parser.py",
        "family": "data",
        "format_class": "data",
        "format_detail": "json",
        "parser_mode": "decoder",
        "trust_level": "high",
        "confidence": 0.92,
        "summary": "JSON decoder-backed parser with stable top-level key and array extraction.",
    },
)
register_parser(
    [".html", ".htm"],
    "html_parser",
    {
        "source": "parsers/html_parser.py",
        "family": "markup",
        "format_class": "markup",
        "format_detail": "html",
        "parser_mode": "html.parser",
        "trust_level": "high",
        "confidence": 0.90,
        "summary": "Structured HTML parser built on Python's standard html.parser streaming API.",
    },
)
register_parser(
    [".md", ".markdown"],
    "md_parser",
    {
        "source": "parsers/md_parser.py",
        "family": "documentation",
        "format_class": "document",
        "format_detail": "markdown",
        "parser_mode": "regex",
        "trust_level": "moderate",
        "confidence": 0.80,
        "summary": "Heading and front-matter parser for Markdown with predictable structural extraction.",
    },
)
register_parser(
    [".csv", ".tsv"],
    "csv_parser",
    {
        "source": "parsers/csv_parser.py",
        "family": "data",
        "format_class": "table",
        "format_detail": "csv-tsv",
        "parser_mode": "dialect-sniff",
        "trust_level": "moderate",
        "confidence": 0.84,
        "summary": "CSV/TSV parser that uses delimiter sniffing and header extraction for tabular files.",
    },
)

# Path hints used to classify template-like, schema-like, and task metadata files.
_TEMPLATE_PATH_RE = re.compile(r"(?:^|/)(?:templates?|examples?)(?:/|$)|(?:^|[._-])template(?:[._-]|$)", re.IGNORECASE)
_SCHEMA_PATH_RE = re.compile(r"(?:^|/)(?:schemas?)(?:/|$)|(?:^|[._-])(?:schema|openapi|swagger)(?:[._-]|$)", re.IGNORECASE)
_TASK_METADATA_PATH_RE = re.compile(r"(?:^|/)(?:\.tasks|tasks)(?:/|$)|node\.tasks", re.IGNORECASE)

# Item types that represent structural or non-code entities and therefore cannot
# carry a JSDoc docstring.  The missing-doc label is suppressed for these types
# in the output formatter so the spec does not show «docstring: none» next to
# every CSS selector, JSON key, Markdown heading, etc.
_STRUCTURAL_ITEM_TYPES: FrozenSet[str] = frozenset(
    {
        # CSS / SCSS
        "selector",
        "css-variable",
        "mixin",
        "css-function",
        "section",        # CSS/HTML section banners
        # HTML
        "meta",
        "title",
        # Markdown
        "heading-1",
        "heading-2",
        "heading-3",
        "heading-4",
        "heading-5",
        "heading-6",
        "frontmatter",
        # JSON / YAML
        "json-key",
        "json-array",
        "yaml-key",
        "yaml-job",
        # CSV
        "csv-column",
        "csv-comment",
        # Misc parser output
        "test",   # individual it/test() cases — title is self-documenting
        "note",   # file-level parse notes
    }
)

# Path hints used to classify template-like, schema-like, and task metadata files.

# Code file extensions for which a missing module-level docstring is noteworthy.
_CODE_DOC_TYPES: FrozenSet[str] = frozenset(
    {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".php"}
)

# Companion audit file name for missing docstring entries.
_PROJECT_DOCS_BASENAME = "PROJECT_DOCS.md"

# Files always excluded regardless of .gitignore (lock files, generated artefacts)
_ALWAYS_SKIP_FILES: FrozenSet[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "composer.lock",
        "Pipfile.lock",
    }
)

# Directories always excluded, regardless of .gitignore
_ALWAYS_SKIP_DIRS: FrozenSet[str] = frozenset(
    {
        "__pycache__",
        ".issues",
        ".tasks",
        ".venv",
        "venv",
        "env",
        ".env",
        ".tox",
        ".git",
        ".svn",
        ".hg",
        "node_modules",
        "vendor",
        ".idea",
        ".vscode",
        "dist",
        "build",
        ".cache",
        ".pytest_cache",
        ".hypothesis",
        "playwright-report",
        "test-results",
        # Generated output / artifact directories
        "output",
        "artifacts",
        "coverage",
        ".nyc_output",
        "logs",
        "tmp",
        "temp",
    }
)

# Skip files larger than this (bytes)
_MAX_FILE_BYTES = 300_000

# In-process cache for imported parser modules keyed by module name.
_PARSER_CACHE: Dict[str, Any] = {}
# Minimum parser confidence required when --fail-on-guarded is enabled.
_FAIL_ON_GUARDED_THRESHOLD = 0.70

# Leading module comment extractors used for file-summary inference.
_LEADING_DOCBLOCK_RE = re.compile(r"^\ufeff?\s*/\*\*(.*?)\*/", re.DOTALL)
_LEADING_PHPDOC_RE = re.compile(r"^\ufeff?\s*(?:<\?php\s*)?/\*\*(.*?)\*/", re.DOTALL)
_LEADING_CSS_COMMENT_RE = re.compile(r"^\ufeff?\s*/\*\s*(.*?)\s*\*/", re.DOTALL)
_LEADING_SQL_COMMENT_RE = re.compile(r"^\ufeff?\s*((?:--[^\n]*\n?){1,6})")
_CSV_COMMENT_RE = re.compile(r"^\ufeff?\s*#\s*(.+)$")

# Relation extraction patterns for JS/CSS/HTML assets.
_JS_IMPORT_RE = re.compile(
    r"^\s*import\s+(?:.+?\s+from\s+)?['\"](?P<target>[^'\"]+)['\"]",
    re.MULTILINE,
)
_JS_EXPORT_FROM_RE = re.compile(
    r"^\s*export\s+.+?\s+from\s+['\"](?P<target>[^'\"]+)['\"]",
    re.MULTILINE,
)
_JS_REQUIRE_RE = re.compile(r"require\(\s*['\"](?P<target>[^'\"]+)['\"]\s*\)")
_CSS_IMPORT_RE = re.compile(
    r"@import\s+(?:url\()?['\"](?P<target>[^'\")]+)['\"]",
    re.IGNORECASE,
)
_HTML_ASSET_RE = re.compile(
    r"<(?:script|img)\b[^>]*\bsrc\s*=\s*['\"](?P<src>[^'\"]+)['\"]|"
    r"<link\b[^>]*\bhref\s*=\s*['\"](?P<href>[^'\"]+)['\"]",
    re.IGNORECASE,
)
# YAML front fields commonly used as one-line file summaries.
_YAML_SUMMARY_RE = re.compile(
    r"^(?P<key>title|name|description|summary)\s*:\s*(?P<value>.+)$",
    re.MULTILINE | re.IGNORECASE,
)

# ── API / endpoint detection patterns ────────────────────────────────────────
# Express/Koa: app.get('/path'), router.post('/path')
_JS_EXPRESS_ROUTE_RE = re.compile(
    r"""(?:app|router|server)\s*\.\s*(get|post|put|delete|patch|all)\s*\(\s*['"`]([^'"`\s]{1,200})['"`]""",
    re.IGNORECASE,
)
# Raw Node/worker routing: if (pathname === '/api/...') / if (path === '/api/...')
_JS_PATH_GUARD_RE = re.compile(
    r"""(?:pathname|path)\s*===?\s*['"`](/[^'"`\s]{1,200})['"`]""",
    re.IGNORECASE,
)
# Method guards inside raw Node/worker handlers: if (req.method === 'GET')
_JS_REQUEST_METHOD_RE = re.compile(
    r"""(?:req|request)\.method\s*===?\s*['"`](GET|POST|PUT|PATCH|DELETE|OPTIONS|HEAD)['"`]""",
    re.IGNORECASE,
)
# Python Flask/FastAPI: @app.route('/path'), @router.get('/path')
_PY_ROUTE_RE = re.compile(
    r"""@(?:\w+)\s*\.\s*(route|get|post|put|delete|patch)\s*\(\s*['"]([^'"]{1,200})['"]""",
    re.IGNORECASE,
)

_FLOW_STAGE_RULES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("input", ("read", "load", "fetch", "discover", "scan", "open")),
    (
        "transform",
        (
            "parse",
            "normalize",
            "validate",
            "build",
            "compute",
            "format",
            "collect",
            "resolve",
            "infer",
            "extract",
            "generate",
            "summar",
        ),
    ),
    ("state", ("write", "save", "persist", "store", "cache", "sync", "update", "set")),
    ("output", ("render", "send", "display", "export", "serve", "emit")),
)

_CORE_PUBLIC_FILE_HINTS: Tuple[Tuple[str, str], ...] = (
    ("public/index.html", "task manager list UI shell"),
    ("public/scripts/task-manager-app.js", "main task manager controller"),
    ("public/scripts/task-database.js", "task data and persistence layer"),
    ("public/scripts/template-validator.js", "task validation layer"),
    ("public/scripts/template-automation.js", "task automation helpers"),
    ("public/graph-display/index.html", "graph-display shell"),
    ("public/graph-display/js/main-graph.js", "graph runtime/controller"),
    ("public/graph-display/js/graph-data.js", "graph data normalization layer"),
    ("public/config/projects-config.js", "runtime project selection config"),
    ("public/tasksDB/registry.json", "project registry and template discovery"),
)

_SUPPORTING_ROOT_HINTS: Tuple[Tuple[str, str], ...] = (
    ("tests", "validation and regression coverage"),
    ("tools", "deployment, worker, and maintenance support"),
    (".github", "CI/CD automation"),
    ("docs", "supporting documentation"),
)


def _find_git_root(start_dir: str) -> Optional[str]:
    """Walk upward from a directory to find the nearest Git root.

    @param start_dir: Starting directory from which to search upward.
    @returns: Absolute path to the nearest directory containing ``.git``, or None.
    """
    current = os.path.normpath(os.path.abspath(start_dir))
    while True:
        if os.path.isdir(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def _default_project_root() -> str:
    """Pick a sensible default root for the current working directory.

    @returns: Nearest Git root above the current directory, or the current directory itself.
    """
    cwd = os.getcwd()
    return _find_git_root(cwd) or cwd


# ══════════════════════════════════════════════════════════════════════════════
# .gitignore filter
# ══════════════════════════════════════════════════════════════════════════════


class GitignoreFilter:
    """Minimal .gitignore semantics using fnmatch (no external deps).

    Supports cascade loading:
    • On init, walks UP to the git root and loads .gitignore files from
      there down to the given root (so subfolder runs respect parent rules).
    • Exposes maybe_load(dir) for the walk loop to pick up nested .gitignore
      files in subdirectories automatically.
    """

    def __init__(self, root: str, root_only: bool = False) -> None:
        """Initialize a gitignore filter scoped to a project root.

        @param root: Root directory whose ignore rules should be applied.
        @param root_only: When True, load only ignore files beneath ``root``.
        """
        self.root = os.path.normpath(os.path.abspath(root))
        # list of (pattern, base_dir, is_negation, dir_only)
        self._rules: List[Tuple[str, str, bool, bool]] = []
        self._loaded: Set[str] = set()  # abs dirs already loaded
        if root_only:
            # Use only .gitignore files inside the requested root path.
            self._load(self.root)
        else:
            # Load from git root downward so parent rules apply even for sub-roots
            git_root = _find_git_root(self.root)
            start = git_root if git_root else self.root
            self._load_cascade(start, self.root)

    def _load_cascade(self, from_dir: str, to_dir: str) -> None:
        """Load ``.gitignore`` files from one directory down to another.

        @param from_dir: Starting directory for the cascade load.
        @param to_dir: Descendant directory where the cascade should stop.
        """
        self._load(from_dir)
        if os.path.normpath(from_dir) == os.path.normpath(to_dir):
            return
        try:
            rel = os.path.relpath(to_dir, from_dir)
        except ValueError:
            return
        current = from_dir
        for part in rel.split(os.sep):
            current = os.path.join(current, part)
            self._load(current)

    def maybe_load(self, directory: str) -> None:
        """Load a directory-local ``.gitignore`` file if not already seen.

        @param directory: Directory whose ``.gitignore`` should be loaded on demand.
        """
        norm = os.path.normpath(os.path.abspath(directory))
        if norm not in self._loaded:
            self._load(norm)

    def _load(self, directory: str) -> None:
        """Load ignore rules from a single directory-level ``.gitignore`` file.

        @param directory: Directory whose ``.gitignore`` file should be parsed.
        """
        norm = os.path.normpath(os.path.abspath(directory))
        if norm in self._loaded:
            return
        self._loaded.add(norm)
        gi_path = os.path.join(directory, ".gitignore")
        if not os.path.isfile(gi_path):
            return
        try:
            with open(gi_path, "r", encoding="utf-8", errors="replace") as fh:
                for raw in fh:
                    line = raw.rstrip("\n")
                    if not line or line.startswith("#"):
                        continue
                    negation = line.startswith("!")
                    pattern = line[1:].strip() if negation else line.strip()
                    dir_only = pattern.endswith("/")
                    if dir_only:
                        pattern = pattern[:-1]
                    self._rules.append((pattern, norm, negation, dir_only))
        except OSError:
            pass

    def _matches_rule(
        self,
        abs_path: str,
        pattern: str,
        base: str,
        dir_only: bool,
        is_dir: bool,
    ) -> bool:
        """Return True when a concrete path matches one ignore rule.

        @param abs_path: Absolute path being tested against the ignore rule.
        @param pattern: Normalized ignore pattern from a ``.gitignore`` file.
        @param base: Directory that owns the ignore rule.
        @param dir_only: Whether the rule should match directories only.
        @param is_dir: Whether ``abs_path`` currently points to a directory.
        @returns: True when the rule matches the provided path.
        """
        if dir_only and not is_dir:
            return False
        name = os.path.basename(abs_path)
        # Relative path from the .gitignore base, forward-slash style
        try:
            rel = os.path.relpath(abs_path, base).replace("\\", "/")
        except ValueError:
            return False
        # .gitignore rules only apply to paths inside the base directory,
        # never to parent or sibling directories.
        if rel.startswith(".."):
            return False

        if "/" in pattern:
            # Anchored to .gitignore location
            pat = pattern.lstrip("/")
            return fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat + "/**")
        else:
            # Match any path component
            if fnmatch.fnmatch(name, pattern):
                return True
            # Also check any ancestor directory component
            for part in rel.split("/")[:-1]:
                if fnmatch.fnmatch(part, pattern):
                    return True
        return False

    def is_ignored(self, abs_path: str) -> bool:
        """Return True when a path should be excluded by loaded ignore rules.

        @param abs_path: Absolute file or directory path to test.
        @returns: True when the path is ignored after evaluating all loaded rules.
        """
        is_dir = os.path.isdir(abs_path)
        result = False
        for pattern, base, negation, dir_only in self._rules:
            if self._matches_rule(abs_path, pattern, base, dir_only, is_dir):
                result = not negation
        return result


# ══════════════════════════════════════════════════════════════════════════════
# Parser dispatch
# ══════════════════════════════════════════════════════════════════════════════


def _get_parser(module_name: str) -> Optional[Any]:
    """Import and cache a parser module by name.

    @param module_name: Importable parser module name such as ``python_parser``.
    @returns: Imported parser module, or None when import fails.
    """
    if module_name not in _PARSER_CACHE:
        try:
            _PARSER_CACHE[module_name] = importlib.import_module(module_name)
        except ImportError as exc:
            print(f"  [warn] Cannot import {module_name}: {exc}", file=sys.stderr)
            _PARSER_CACHE[module_name] = None
    return _PARSER_CACHE[module_name]


def _parser_spec_metadata(module_name: str) -> Dict[str, Any]:
    """Return parser registry metadata for a parser module.

    @param module_name: Importable parser module name such as ``python_parser``.
    @returns: Parser registry metadata with dynamic runtime adjustments applied.
    """
    meta = dict(_PARSER_SPECS.get(module_name, {}))
    if module_name == "yaml_parser":
        try:
            import yaml as _yaml  # type: ignore  # noqa: F401
        except ImportError:
            meta["parser_mode"] = "regex-fallback"
            meta["trust_level"] = "guarded"
            meta["confidence"] = 0.52
            meta["summary"] = (
                "YAML parsing is running in regex fallback mode; nested structure trust is reduced until PyYAML is available."
            )
    meta["module_name"] = module_name
    return meta


def _classify_file(abs_path: str, module_name: str) -> Dict[str, Any]:
    """Classify a file into parser family and graph subgroup metadata.

    @param abs_path: Absolute path to the file being classified.
    @param module_name: Parser module selected for the file.
    @returns: Classification metadata suitable for reports and graph output.
    """
    meta = _parser_spec_metadata(module_name)
    rel_posix = abs_path.replace("\\", "/").lower()
    format_class = meta.get("format_class", "unknown")
    if _TASK_METADATA_PATH_RE.search(rel_posix):
        format_class = "task-metadata"
    elif _SCHEMA_PATH_RE.search(rel_posix):
        format_class = "schema"
    elif _TEMPLATE_PATH_RE.search(rel_posix):
        format_class = "template"
    return {
        **meta,
        "format_class": format_class,
        "group_path": [
            meta.get("family", "unknown"),
            format_class,
            meta.get("format_detail", "unknown"),
        ],
    }


def _make_diagnostic(level: str, code: str, message: str) -> Dict[str, str]:
    """Build a normalized parser diagnostic record.

    @param level: Diagnostic severity such as ``error`` or ``warning``.
    @param code: Stable machine-readable diagnostic code.
    @param message: Human-readable diagnostic message.
    @returns: Normalized diagnostic mapping.
    """
    return {"level": level, "code": code, "message": message}


def _collect_parser_diagnostics(
    abs_path: str,
    parser_meta: Dict[str, Any],
    defs: List[Dict[str, Any]],
    content: Optional[str] = None,
) -> List[Dict[str, str]]:
    """Collect explicit parse diagnostics for formats with silent fallbacks.

    @param abs_path: Absolute path to the file being analyzed.
    @param parser_meta: Parser metadata selected for the file.
    @param defs: Parsed definition entries already returned for the file.
    @param content: Optional cached file contents.
    @returns: Structured diagnostic entries describing parse quality issues.
    """
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = _read_text_file(abs_path)
    if not content.strip():
        return []

    diagnostics: List[Dict[str, str]] = []

    if ext == ".json":
        try:
            json.loads(content)
        except json.JSONDecodeError as exc:
            diagnostics.append(
                _make_diagnostic(
                    "error",
                    "invalid-json",
                    f"JSON parse failed at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                )
            )

    elif ext in {".yml", ".yaml"}:
        if parser_meta.get("parser_mode") == "regex-fallback":
            diagnostics.append(
                _make_diagnostic(
                    "warning",
                    "yaml-regex-fallback",
                    "PyYAML is unavailable; YAML extraction is running in regex fallback mode.",
                )
            )
        else:
            try:
                import yaml as _yaml  # type: ignore

                _yaml.safe_load(content)
            except Exception as exc:  # noqa: BLE001
                diagnostics.append(
                    _make_diagnostic(
                        "error",
                        "invalid-yaml",
                        f"YAML parse failed: {exc}",
                    )
                )

    elif ext == ".py":
        try:
            ast.parse(content, filename=abs_path)
        except SyntaxError as exc:
            diagnostics.append(
                _make_diagnostic(
                    "error",
                    "invalid-python",
                    f"Python parse failed at line {exc.lineno}: {exc.msg}",
                )
            )

    elif ext in {".csv", ".tsv"} and not defs:
        diagnostics.append(
            _make_diagnostic(
                "warning",
                "tabular-header-missing",
                "No delimited header row could be identified for this tabular file.",
            )
        )

    return diagnostics


def _diagnostic_note_defs(diagnostics: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Convert diagnostics into note entries for visible file-structure output.

    @param diagnostics: Parser diagnostics collected for a file.
    @returns: Synthetic note entries that surface diagnostics in the report.
    """
    notes: List[Dict[str, Any]] = []
    for diagnostic in diagnostics:
        level = diagnostic.get("level", "info")
        if level not in {"error", "warning"}:
            continue
        message = diagnostic.get("message", "parser diagnostic")
        notes.append(
            {
                "name": f"({level}: {diagnostic.get('code', 'diagnostic')})",
                "type": "note",
                "parent": "",
                "signature": f"[{level}] {message}",
                "docstring": "",
                "line": 0,
            }
        )
    return notes


def _evaluate_completeness(
    abs_path: str,
    parser_meta: Dict[str, Any],
    defs: List[Dict[str, Any]],
    diagnostics: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Evaluate completeness gates for major structured format classes.

    @param abs_path: Absolute path to the file being evaluated.
    @param parser_meta: Parser metadata selected for the file.
    @param defs: Parsed definition entries for the file.
    @param diagnostics: Structured parse diagnostics for the file.
    @returns: Completeness status and criteria for machine-readable consumers.
    """
    _ = abs_path
    format_detail = str(parser_meta.get("format_detail") or "")
    format_class = str(parser_meta.get("format_class") or "")
    has_error = any(item.get("level") == "error" for item in diagnostics)

    status = "not-applicable"
    criteria: List[str] = []
    notes: List[str] = []

    if format_detail == "json":
        criteria = ["valid JSON document", "top-level JSON structure extracted"]
        if has_error:
            status = "failed"
        elif any(item.get("type") in {"json-key", "json-array"} for item in defs):
            status = "complete"
        else:
            status = "partial"
            notes.append("The document parsed but no top-level JSON keys or root array summary were emitted.")

    elif format_detail == "yaml":
        criteria = ["valid YAML document", "top-level YAML structure extracted"]
        if has_error:
            status = "failed"
        elif parser_meta.get("parser_mode") == "regex-fallback":
            status = "partial"
            notes.append("Regex fallback mode reduces trust for nested YAML structures.")
        elif any(str(item.get("type", "")).startswith("yaml-") for item in defs):
            status = "complete"
        else:
            status = "partial"
            notes.append("YAML parsed successfully but no top-level keys were emitted.")

    elif format_class == "template" and parser_meta.get("family") != "code":
        criteria = ["template file exposes structural anchors"]
        if any(item.get("type") != "note" for item in defs):
            status = "complete"
        else:
            status = "partial"
            notes.append("Template file was detected but yielded no named structural anchors.")

    return {"status": status, "criteria": criteria, "notes": notes}


def _compact_text(text: str, limit: int = 200) -> str:
    """Collapse whitespace and truncate text to a fixed character limit.

    @param text: Raw text to normalize and shorten.
    @param limit: Maximum number of characters to retain.
    @returns: Single-line compact text clipped to the requested length.
    """
    clean = " ".join((text or "").split())
    return clean[:limit]


def _normalize_file_summary_text(text: str) -> str:
    """Normalize a module docstring so it becomes a clean file summary.

    @param text: Raw module-level summary text extracted from source.
    @returns: Compacted summary text with banner lines and separators removed.
    """
    lines = [line.rstrip() for line in (text or "").splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    if len(lines) >= 2 and re.fullmatch(r"[\w.-]+\.[A-Za-z0-9]+", lines[0].strip()):
        lines = lines[1:]
    if len(lines) >= 2 and re.fullmatch(r"[=-]{3,}", lines[1].strip()):
        lines = lines[2:]
    elif lines and re.fullmatch(r"[=-]{3,}", lines[0].strip()):
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines.pop(0)
    return _compact_text("\n".join(lines))


def _docblock_summary(raw: str) -> str:
    """Extract the first narrative paragraph from a block comment body.

    @param raw: Inner text captured from a docblock comment.
    @returns: First non-tag summary line collapsed to a single string.
    """
    lines: List[str] = []
    for raw_line in raw.splitlines():
        line = raw_line.strip().lstrip("*").strip()
        if line.startswith("@") or (not line and lines):
            break
        if line:
            lines.append(line)
    return _compact_text(" ".join(lines))


def _normalize_summary_from_mapping(data: Any) -> str:
    """Build a one-line summary from common mapping keys.

    @param data: Mapping-like object that may contain title and description keys.
    @returns: Compacted summary composed from title, name, description, or summary fields.
    """
    if not isinstance(data, dict):
        return ""
    title = ""
    for key in ("title", "name"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            title = value.strip()
            break
    description = ""
    for key in ("description", "summary", "excerpt"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            description = value.strip()
            break
    if title and description:
        return _compact_text(f"{title} — {description}")
    return _compact_text(title or description)


def _read_text_file(abs_path: str) -> str:
    """Read a text file as UTF-8 with replacement semantics.

    @param abs_path: Absolute path to the file to read.
    @returns: File contents, or an empty string when reading fails.
    """
    try:
        with open(abs_path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _first_def(defs: List[Dict[str, Any]], types: Set[str]) -> Optional[Dict[str, Any]]:
    """Return the first parsed definition whose type matches a given set.

    @param defs: Parsed definition entries to scan.
    @param types: Definition types that should be considered a match.
    @returns: First matching definition entry, or None when no match exists.
    """
    for item in defs:
        if item.get("type") in types:
            return item
    return None


def _extract_python_module_docstring(content: str) -> str:
    """Extract a module docstring from Python source without building a full AST.

    @param content: Raw Python source code text.
    @returns: Decoded module docstring value, or an empty string when absent.
    """
    try:
        tokens = tokenize.generate_tokens(io.StringIO(content).readline)
        for tok in tokens:
            if tok.type in (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT):
                continue
            if tok.type == tokenize.STRING:
                try:
                    value = ast.literal_eval(tok.string)
                except (SyntaxError, ValueError):
                    return ""
                return value if isinstance(value, str) else ""
            # First meaningful token is not a string literal, so no module docstring.
            return ""
    except (tokenize.TokenError, SyntaxError):
        return ""
    return ""


def _extract_file_summary(
    abs_path: str,
    defs: List[Dict[str, Any]],
    content: Optional[str] = None,
) -> str:
    """Infer a short file summary from content and parsed definitions.

    @param abs_path: Absolute path to the file being summarized.
    @param defs: Parsed definitions already extracted from the file.
    @returns: Compact file summary text, or an empty string when no summary is found.
    """
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = _read_text_file(abs_path)
    if not content:
        return ""

    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        match = _LEADING_DOCBLOCK_RE.match(content)
        return _docblock_summary(match.group(1)) if match else ""

    if ext == ".py":
        return _normalize_file_summary_text(_extract_python_module_docstring(content))

    if ext in {".php"}:
        match = _LEADING_PHPDOC_RE.match(content)
        return _docblock_summary(match.group(1)) if match else ""

    if ext in {".md", ".markdown"}:
        frontmatter = _first_def(defs, {"frontmatter"})
        if frontmatter and frontmatter.get("docstring"):
            return _compact_text(frontmatter["docstring"])
        heading = _first_def(defs, {"heading-1", "heading-2"})
        return _compact_text(heading.get("name", "")) if heading else ""

    if ext in {".html", ".htm"}:
        meta = next((d for d in defs if d.get("type") == "meta" and d.get("docstring")), None)
        if meta:
            return _compact_text(meta["docstring"])
        title = _first_def(defs, {"title", "heading-1"})
        return _compact_text(title.get("name", "")) if title else ""

    if ext in {".css", ".scss", ".sass"}:
        match = _LEADING_CSS_COMMENT_RE.match(content)
        if match:
            summary = _compact_text(match.group(1).replace("=", " ").replace("-", " "))
            if len(summary.split()) >= 3:
                return summary
        section = _first_def(defs, {"section"})
        if section:
            candidate = _compact_text(section.get("name", ""))
            if len(candidate.split()) >= 3:
                return candidate
        return ""

    if ext == ".json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return ""
        return _normalize_summary_from_mapping(data)

    if ext in {".yml", ".yaml"}:
        fields: Dict[str, str] = {}
        for match in _YAML_SUMMARY_RE.finditer(content):
            key = match.group("key").lower()
            fields.setdefault(key, match.group("value").strip().strip('"\''))
        return _normalize_summary_from_mapping(fields)

    if ext in {".csv", ".tsv"}:
        match = _CSV_COMMENT_RE.match(content)
        return _compact_text(match.group(1)) if match else ""

    if ext == ".sql":
        match = _LEADING_SQL_COMMENT_RE.match(content)
        if not match:
            return ""
        lines = [line[2:].strip() for line in match.group(1).splitlines() if line.strip().startswith("--")]
        return _compact_text(" ".join(lines))

    return ""


def _dedupe_named_entries(entries: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Deduplicate relation-like entries while preserving order.

    @param entries: Relation entries containing ``kind`` and ``target`` fields.
    @returns: Deduplicated entries in their original order.
    """
    seen: Set[Tuple[str, str]] = set()
    deduped: List[Dict[str, str]] = []
    for entry in entries:
        key = (entry.get("kind", ""), entry.get("target", ""))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entry)
    return deduped


def _extract_relations(abs_path: str, content: Optional[str] = None) -> List[Dict[str, str]]:
    """Extract import and asset relations declared within a file.

    @param abs_path: Absolute path to the file whose relations should be parsed.
    @returns: Deduplicated relation entries inferred from the file contents.
    """
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = _read_text_file(abs_path)
    if not content:
        return []

    entries: List[Dict[str, str]] = []

    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        for match in _JS_IMPORT_RE.finditer(content):
            entries.append({"kind": "import", "target": match.group("target")})
        for match in _JS_EXPORT_FROM_RE.finditer(content):
            entries.append({"kind": "export-from", "target": match.group("target")})
        for match in _JS_REQUIRE_RE.finditer(content):
            entries.append({"kind": "require", "target": match.group("target")})

    elif ext == ".py":
        try:
            tree = ast.parse(content, filename=abs_path)
        except SyntaxError:
            return []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    entries.append({"kind": "import", "target": alias.name})
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                relative = "." * node.level
                entries.append({"kind": "import-from", "target": f"{relative}{module}" or relative or "(relative)"})

    elif ext in {".css", ".scss", ".sass"}:
        for match in _CSS_IMPORT_RE.finditer(content):
            entries.append({"kind": "import", "target": match.group("target")})

    elif ext in {".html", ".htm"}:
        for match in _HTML_ASSET_RE.finditer(content):
            target = match.group("src") or match.group("href")
            if target:
                entries.append({"kind": "asset", "target": target})

    return _dedupe_named_entries(entries)


def _looks_like_http_endpoint(path_value: str) -> bool:
    """Return True when a path string looks like a documented HTTP endpoint.

    @param path_value: Candidate HTTP path value extracted from source code.
    @returns: True when the path matches the endpoint patterns this tool documents.
    """
    return path_value == "/health" or path_value.startswith("/api")


def _extract_braced_block(content: str, open_brace_index: int) -> str:
    """Return a balanced brace-delimited block from source text.

    @param content: Full source text containing the block to extract.
    @param open_brace_index: Character offset of the opening ``{``.
    @returns: Inner block text without the outer braces, or an empty string on failure.
    """
    if open_brace_index < 0 or open_brace_index >= len(content):
        return ""
    if content[open_brace_index] != "{":
        return ""

    depth = 0
    for idx in range(open_brace_index, len(content)):
        ch = content[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return content[open_brace_index + 1 : idx]
    return ""


def _extract_js_guarded_routes(content: str) -> List[Dict[str, str]]:
    """Extract raw Node or worker routes guarded by path and method checks.

    @param content: Full JavaScript or TypeScript source text to inspect.
    @returns: Route entries inferred from pathname guards and request-method checks.
    """
    entries: List[Dict[str, str]] = []

    for match in _JS_PATH_GUARD_RE.finditer(content):
        path_value = match.group(1)
        if not _looks_like_http_endpoint(path_value):
            continue

        line_end = content.find("\n", match.end())
        if line_end == -1:
            line_end = len(content)

        header_slice = content[match.start() : line_end]
        methods = [method.upper() for method in _JS_REQUEST_METHOD_RE.findall(header_slice)]

        if not methods:
            search_end = min(len(content), match.end() + 200)
            open_brace_index = content.find("{", match.end(), search_end)
            if open_brace_index != -1:
                block = _extract_braced_block(content, open_brace_index)
                methods = [method.upper() for method in _JS_REQUEST_METHOD_RE.findall(block)]

        if not methods:
            methods = ["GET"]

        for method in methods:
            entries.append({"method": method, "path": path_value, "kind": "route"})

    return entries


def _string_values_from_ast(node: ast.AST) -> List[str]:
    """Return string literal values from a simple AST node shape.

    @param node: AST node that may represent a string or a list/tuple of strings.
    @returns: Extracted string literal values in source order.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values: List[str] = []
        for item in node.elts:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                values.append(item.value)
        return values
    return []


def _extract_python_decorated_routes(content: str) -> List[Dict[str, str]]:
    """Extract Python HTTP routes from decorator calls using the AST.

    Supports ``@router.get('/x')`` and ``@router.route('/x', methods=['POST'])``
    style decorators without relying on regex-only method inference.

    @param content: Python source text to inspect.
    @returns: Route entries inferred from function decorators.
    """
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []

    entries: List[Dict[str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            route_kind = decorator.func.attr.lower()
            if route_kind not in {"route", "get", "post", "put", "delete", "patch"}:
                continue
            if not decorator.args:
                continue
            path_values = _string_values_from_ast(decorator.args[0])
            if not path_values:
                continue
            path_ = path_values[0]
            if not _looks_like_http_endpoint(path_):
                continue

            methods = [route_kind.upper()]
            if route_kind == "route":
                methods = []
                for kw in decorator.keywords:
                    if kw.arg == "methods":
                        methods = [value.upper() for value in _string_values_from_ast(kw.value)]
                        break
                if not methods:
                    methods = ["GET"]

            for method in methods:
                entries.append({"method": method, "path": path_, "kind": "route"})
    return entries


def _is_test_rel_path(rel_path: str) -> bool:
    """Return True when a project-relative path points to a test file."""
    rel_posix = rel_path.replace("\\", "/").lower()
    parts = rel_posix.split("/")
    basename = parts[-1] if parts else ""
    return (
        any(part in {"tests", "test", "__tests__", "spec"} for part in parts)
        or basename.startswith("test_")
        or basename.endswith(".test.js")
        or basename.endswith(".spec.js")
        or basename.endswith(".test.ts")
        or basename.endswith(".spec.ts")
        or basename.endswith("_test.py")
    )


def _extract_apis(abs_path: str, content: Optional[str] = None) -> List[Dict[str, str]]:
    """Detect provider-defined HTTP endpoints declared in a file.

    The ``## API endpoints`` section is intended to document the project's
    server/worker contract, not every client fetch() call.  Only route
    providers are reported here.

    @param abs_path: Absolute path to the file whose routes should be detected.
    @returns: Deduplicated route entries declared by the file.
    """
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = _read_text_file(abs_path)
    if not content:
        return []

    entries: List[Dict[str, str]] = []

    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        for m in _JS_EXPRESS_ROUTE_RE.finditer(content):
            path_ = m.group(2)
            if _looks_like_http_endpoint(path_):
                entries.append({"method": m.group(1).upper(), "path": path_, "kind": "route"})
        entries.extend(_extract_js_guarded_routes(content))

    elif ext == ".py":
        ast_entries = _extract_python_decorated_routes(content)
        if ast_entries:
            entries.extend(ast_entries)
        else:
            for m in _PY_ROUTE_RE.finditer(content):
                method = "GET" if m.group(1).lower() == "route" else m.group(1).upper()
                path_ = m.group(2)
                if _looks_like_http_endpoint(path_):
                    entries.append({"method": method, "path": path_, "kind": "route"})

    # Deduplicate while preserving order
    seen: Set[Tuple[str, str]] = set()
    result: List[Dict[str, str]] = []
    for e in entries:
        key = (e["method"], e["path"])
        if key not in seen:
            seen.add(key)
            result.append(e)
    return result


def _infer_flow(defs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Infer high-level flow stages from parsed symbol names.

    @param defs: Parsed definition entries for a single file.
    @returns: Ordered flow-stage entries inferred from callable symbol names.
    """
    # Only callable/class symbols carry flow intent; skip constants/regex vars
    _FLOW_ELIGIBLE_TYPES = {"function", "method", "class", "interface", "trait"}
    candidates = [
        item.get("name", "")
        for item in defs
        if item.get("type") in _FLOW_ELIGIBLE_TYPES and item.get("name")
    ]
    flow: List[Dict[str, Any]] = []
    for stage, keywords in _FLOW_STAGE_RULES:
        signals: List[str] = []
        for name in candidates:
            lowered = name.lower()
            if any(keyword in lowered for keyword in keywords):
                if name not in signals:
                    signals.append(name)
        if signals:
            flow.append({"stage": stage, "signals": signals[:4]})
    return flow


def _normalize_report(abs_path: str, raw: Any) -> Dict[str, Any]:
    """Normalize parser output into the standard per-file report shape.

    @param abs_path: Absolute path to the file that was parsed.
    @param raw: Raw parser output, either a defs list or a report-like dict.
    @returns: Standardized report dict containing defs, summary, relations, flow, and APIs.
    """
    if isinstance(raw, dict):
        defs = list(raw.get("defs") or [])
        file_summary = _compact_text(raw.get("file_summary") or "")
        relations = list(raw.get("relations") or [])
        flow = list(raw.get("flow") or [])
        calls = list(raw.get("calls") or [])
    else:
        defs = list(raw or [])
        file_summary = ""
        relations = []
        flow = []
        calls = []

    shared_content: Optional[str] = None
    if not file_summary or not relations:
        shared_content = _read_text_file(abs_path)

    if not file_summary:
        file_summary = _extract_file_summary(abs_path, defs, content=shared_content)
    if not relations:
        relations = _extract_relations(abs_path, content=shared_content)
    if not flow:
        flow = _infer_flow(defs)
    apis = _extract_apis(abs_path, content=shared_content)

    return {
        "defs": defs,
        "file_summary": file_summary,
        "relations": relations,
        "flow": flow,
        "apis": apis,
        "calls": calls,
    }


def parse_file_report(abs_path: str) -> Dict[str, Any]:
    """Parse one file and return the normalized report plus derived metadata.

    @param abs_path: Absolute path to the file to parse.
    @returns: Standard file report with defs, file summary, relations, flow, and API entries.
    """
    ext = Path(abs_path).suffix.lower()
    module_name = _EXT_MAP.get(ext)
    if module_name is None:
        return {"defs": [], "file_summary": "", "relations": [], "flow": [], "apis": []}
    if os.path.getsize(abs_path) > _MAX_FILE_BYTES:
        return {
            "defs": [
                {
                    "name": "(file too large — skipped)",
                    "type": "note",
                    "parent": "",
                    "signature": "",
                    "docstring": "",
                    "line": 0,
                }
            ],
            "file_summary": "",
            "relations": [],
            "flow": [],
            "apis": [],
        }
    mod = _get_parser(module_name)
    if mod is None:
        return {"defs": [], "file_summary": "", "relations": [], "flow": [], "apis": [], "calls": []}
    parser_meta = _classify_file(abs_path, module_name)
    diagnostics: List[Dict[str, str]] = []
    try:
        # Use parse_report() when available (returns defs + call-site data)
        if hasattr(mod, "parse_report"):
            raw = mod.parse_report(abs_path)
        else:
            raw = mod.parse(abs_path)
    except Exception as exc:  # noqa: BLE001
        diagnostics.append(
            _make_diagnostic("error", "parser-exception", f"{module_name} raised an exception: {exc}")
        )
        raw = [
            {
                "name": f"(parse error: {exc})",
                "type": "note",
                "parent": "",
                "signature": "",
                "docstring": "",
                "line": 0,
            }
        ]
    report = _normalize_report(abs_path, raw)
    diagnostics.extend(
        _collect_parser_diagnostics(
            abs_path,
            parser_meta,
            report.get("defs", []),
        )
    )
    note_defs = _diagnostic_note_defs(diagnostics)
    if note_defs:
        report["defs"] = note_defs + list(report.get("defs") or [])
    report["parser"] = parser_meta
    report["diagnostics"] = diagnostics
    report["completeness"] = _evaluate_completeness(
        abs_path,
        parser_meta,
        report.get("defs", []),
        diagnostics,
    )
    return report


def parse_file(abs_path: str) -> List[Dict[str, Any]]:
    """Parse one file and return only its extracted definition entries.

    @param abs_path: Absolute path to the file to parse.
    @returns: Definition entries extracted from the file.
    """
    return parse_file_report(abs_path)["defs"]


# ══════════════════════════════════════════════════════════════════════════════
# Directory tree builder
# ══════════════════════════════════════════════════════════════════════════════


def _build_flat_listing(root: str, gi: GitignoreFilter, output_path: Optional[str] = None) -> List[str]:
    """Return a flat, sorted listing of directories and files under a root.

    @param root: Root directory to walk.
    @param gi: Gitignore filter used to exclude ignored paths.
    @param output_path: Optional output file path to omit from the listing.
    @returns: Sorted relative directory and file paths beneath the root.
    """
    files = walk_project(root, gi)
    skip_norm = (
        os.path.normcase(os.path.normpath(output_path)) if output_path else None
    )
    dirs: Set[str] = set()
    file_paths: List[str] = []
    for abs_path, rel_path in files:
        if skip_norm and os.path.normcase(os.path.normpath(abs_path)) == skip_norm:
            continue
        rel_norm = os.path.normpath(rel_path)
        parent = os.path.dirname(rel_norm)
        while parent:
            dirs.add(parent)
            parent = os.path.dirname(parent)
        file_paths.append(rel_norm)

    listing = sorted(dirs, key=lambda path: path.lower())
    listing.extend(sorted(file_paths, key=lambda path: path.lower()))
    return listing


def _build_folder_structure_lines(
    root: str,
    gi: GitignoreFilter,
    output_path: Optional[str] = None,
) -> List[str]:
    """Return the rendered folder structure listing using relative paths.

    @param root: Root directory to walk.
    @param gi: Gitignore filter used to exclude ignored paths.
    @param output_path: Optional output file path to omit from the listing.
    @returns: Sorted relative directory and file paths for Markdown output.
    """
    return [
        rel_path.replace("\\", "/")
        for rel_path in _build_flat_listing(root, gi, output_path=output_path)
    ]


def _build_tree(
    directory: str,
    gi: GitignoreFilter,
    prefix: str = "",
    depth: int = 0,
    max_depth: int = 6,
) -> List[str]:
    """Build a printable tree representation for a directory hierarchy.

    @param directory: Directory whose children should be rendered.
    @param gi: Gitignore filter used to exclude ignored paths.
    @param prefix: Prefix string used for nested tree indentation.
    @param depth: Current recursion depth.
    @param max_depth: Maximum recursion depth; ``0`` means unlimited.
    @returns: Tree lines representing the directory contents.
    """
    if max_depth > 0 and depth >= max_depth:
        return [f"{prefix}    ..."]

    # Pick up any .gitignore in this directory before listing
    gi.maybe_load(directory)

    lines: List[str] = []
    try:
        raw = sorted(os.listdir(directory))
    except PermissionError:
        return lines

    items: List[Tuple[str, str, bool]] = []
    for name in raw:
        abs_p = os.path.join(directory, name)
        is_dir = os.path.isdir(abs_p)
        if is_dir and name in _ALWAYS_SKIP_DIRS:
            continue
        if not is_dir and name in _ALWAYS_SKIP_FILES:
            continue
        if gi.is_ignored(abs_p):
            continue
        items.append((name, abs_p, is_dir))

    for i, (name, abs_p, is_dir) in enumerate(items):
        last = i == len(items) - 1
        connector = "└── " if last else "├── "
        ext_prefix = "    " if last else "│   "
        lines.append(f"{prefix}{connector}{name}{'/' if is_dir else ''}")
        if is_dir:
            lines.extend(
                _build_tree(abs_p, gi, prefix + ext_prefix, depth + 1, max_depth)
            )
    return lines


# ══════════════════════════════════════════════════════════════════════════════
# Output formatter
# ══════════════════════════════════════════════════════════════════════════════


def _fmt_doc(doc: str, missing_label: str = "", quality_label: str = "") -> str:
    """Return a truncated single-line annotation for a symbol docstring.

    @param doc: Parsed docstring preview text for the symbol.
    @param missing_label: Fallback label to show when the symbol has no docstring.
    @param quality_label: Optional quality warning label produced by the checker.
    @returns: Formatted ``«... »`` annotation text, or an empty string.
    """
    effective_label = quality_label or missing_label
    if not doc:
        return f"  «{effective_label}»" if effective_label else ""
    if quality_label:
        clean = " ".join(doc.split())
        return f"  «{clean[:100]} ⚠ {quality_label}»"
    clean = " ".join(doc.split())
    return f"  «{clean[:120]}»"


def _trust_badge_prefix(parser_meta: Dict[str, Any]) -> str:
    """Return an inline trust badge prefix for non-high-confidence parsers.

    @param parser_meta: Parser metadata attached to the current file report.
    @returns: Prefix such as ``[trust-guarded] `` or an empty string.
    """
    trust_level = str(parser_meta.get("trust_level") or "")
    confidence = parser_meta.get("confidence")
    if trust_level in {"guarded", "moderate"} or (
        isinstance(confidence, (int, float)) and confidence < _FAIL_ON_GUARDED_THRESHOLD
    ):
        return f"[trust-{trust_level or 'unknown'}] "
    return ""


def _format_file_section(
    rel_path: str,
    defs_or_report: Any,
    missing_label: str = "",
    include_file_summary: bool = True,
) -> List[str]:
    """Render the file-structure block for one parsed file.

    @param rel_path: Project-relative file path being rendered.
    @param defs_or_report: Parsed defs list or full report dict for the file.
    @param missing_label: Label to show when a code symbol has no docstring.
    @param include_file_summary: Whether to include the inferred file-summary line.
    @returns: Markdown-ready lines representing the file structure section.
    """
    rel_posix = rel_path.replace("\\", "/")
    if isinstance(defs_or_report, dict):
        defs = list(defs_or_report.get("defs") or [])
        file_summary = defs_or_report.get("file_summary") or ""
        quality_map: Dict[Any, Any] = defs_or_report.get("quality") or {}
        parser_meta = defs_or_report.get("parser") or {}
    else:
        defs = list(defs_or_report or [])
        file_summary = ""
        quality_map = {}
        parser_meta = {}

    def _ql(d: Dict[str, Any]) -> str:
        if not quality_map or not _HAS_DOCSTRING_CHECKER:
            return ""
        q = quality_map.get((d.get("name", ""), int(d.get("line", 0))), {})
        return _docstring_checker.format_quality_label(q, missing_label) if q else ""

    if not defs and not file_summary:
        return [f"structure from {rel_posix}:  (no extractable definitions)", ""]

    lines: List[str] = []
    lines.append(f"structure from {rel_posix}:")
    trust_prefix = _trust_badge_prefix(parser_meta)
    if include_file_summary:
        if file_summary:
            lines.append(f"    [file-summary] {file_summary}")
        elif defs and Path(rel_path).suffix.lower() in _CODE_DOC_TYPES:
            lines.append("    [file-summary] No top-level file docstring detected")

    # Partition by type
    classes = [d for d in defs if d["type"] in ("class", "interface", "trait", "enum")]
    methods = [d for d in defs if d["type"] == "method"]
    functions = [d for d in defs if d["type"] == "function" and not d["parent"]]
    constants = [d for d in defs if d["type"] == "constant" and not d["parent"]]
    other = [
        d
        for d in defs
        if d["type"]
        not in ("class", "interface", "trait", "enum", "method", "function", "constant")
    ]

    # --- Top-level constants
    for c in constants:
        lines.append(f"    {trust_prefix}{c['signature']}{_fmt_doc(c['docstring'], missing_label, _ql(c))}")

    # --- Classes / interfaces / traits
    for cls in classes:
        lines.append(f"    {trust_prefix}{cls['signature']}{_fmt_doc(cls['docstring'], missing_label, _ql(cls))}:")
        cls_methods = [m for m in methods if m["parent"] == cls["name"]]
        for m in cls_methods:
            lines.append(f"        {trust_prefix}{m['signature']}{_fmt_doc(m['docstring'], missing_label, _ql(m))}")
        lines.append("")

    # --- Top-level functions
    for fn in functions:
        lines.append(f"    {trust_prefix}{fn['signature']}{_fmt_doc(fn['docstring'], missing_label, _ql(fn))}")

    # --- Other (headings, meta, sections, SQL tables, json-keys, yaml-keys, describe/test, etc.)
    for item in other:
        tag = f"[{item['type']}]"
        # Structural items (selectors, keys, headings, …) cannot carry a JSDoc block;
        # suppress the missing-doc label for them to avoid noise.
        item_label = "" if item["type"] in _STRUCTURAL_ITEM_TYPES else missing_label
        doc = _fmt_doc(item["docstring"], item_label, _ql(item))
        if item["type"] in {"describe", "test"}:
            sig = item["name"]
        else:
            sig = item.get("signature") or item["name"]
        lines.append(f"    {trust_prefix}{tag} {sig}{doc}")

    lines.append("")
    return lines


def _format_parser_trust_section(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[str]:
    """Render parser trust, diagnostics posture, and roadmap notes.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Markdown-ready lines describing parser trust and product gaps.
    """
    parser_lines: List[str] = ["## Parser trust", "", "per parser:"]
    for module_name in sorted(_PARSER_SPECS):
        meta = _parser_spec_metadata(module_name)
        confidence = meta.get("confidence")
        confidence_text = f"{confidence:.2f}" if isinstance(confidence, (int, float)) else "n/a"
        parser_lines.append(
            "    "
            f"[trust-{meta.get('trust_level', 'unknown')}] {meta.get('source', module_name)} — "
            f"{meta.get('summary', '')} Mode: {meta.get('parser_mode', 'unknown')}; confidence {confidence_text}."
        )

    warning_count = 0
    error_count = 0
    partial_count = 0
    for _, report in file_reports:
        for diagnostic in report.get("diagnostics") or []:
            if diagnostic.get("level") == "warning":
                warning_count += 1
            elif diagnostic.get("level") == "error":
                error_count += 1
        completeness = report.get("completeness") or {}
        if completeness.get("status") == "partial":
            partial_count += 1

    parser_lines += [
        "",
        "project-wide parser coverage:",
        "",
        "| parser | mode | trust | avg confidence | files |",
        "| --- | --- | --- | ---: | ---: |",
    ]

    parser_rows: Dict[str, Dict[str, Any]] = {}
    unsupported_files = 0
    for _rel_path, report in file_reports:
        parser_meta = report.get("parser") or {}
        module_name = str(parser_meta.get("module_name") or "").strip()
        if not module_name:
            unsupported_files += 1
            continue
        row = parser_rows.setdefault(
            module_name,
            {
                "mode": str(parser_meta.get("parser_mode") or "unknown"),
                "trust": str(parser_meta.get("trust_level") or "unknown"),
                "confidence_sum": 0.0,
                "confidence_count": 0,
                "files": 0,
            },
        )
        confidence = parser_meta.get("confidence")
        if isinstance(confidence, (int, float)):
            row["confidence_sum"] += float(confidence)
            row["confidence_count"] += 1
        row["files"] += 1

    for module_name in sorted(parser_rows):
        row = parser_rows[module_name]
        avg_confidence = (
            row["confidence_sum"] / row["confidence_count"]
            if row["confidence_count"]
            else 0.0
        )
        parser_lines.append(
            f"| {module_name} | {row['mode']} | {row['trust']} | {avg_confidence:.2f} | {row['files']} |"
        )

    parser_lines += [
        "",
        "current posture:",
        f"    [diagnostics] {error_count} parser errors and {warning_count} parser warnings were surfaced explicitly in this scan.",
        f"    [completeness] {partial_count} files are currently marked partial by JSON, YAML, or template completeness gates.",
        f"    [unsupported] {unsupported_files} files used unsupported extensions and were excluded from parser coverage metrics.",
        "",
        "market-facing gaps:",
        "    [gap] PHP, SQL, and CSS extraction still depend on heuristic parsers, so low-confidence outputs remain concentrated outside the JS/TS path.",
        "    [gap] The benchmark corpus scaffolding is now present, but published external accuracy results still depend on running and curating those repo baselines.",
        "    [gap] The project now ships HTML and public API surfaces, but adoption still depends on clearer release packaging beyond direct repository use.",
        "",
        "roadmap:",
        "    [next] Raise trust on PHP, SQL, and CSS by replacing heuristic scanners with stronger parse backends or narrower confidence policies.",
        "    [next] Run and publish the benchmark corpus across fixed-SHA repositories so precision and recall claims are externally reviewable.",
        "    [next] Add packaging metadata and release automation for the public Python API and plugin examples.",
        "    [next] Expand the HTML viewer from static navigation into richer filtering and graph exploration.",
        "",
        "overall assessment:",
        "    [score] 8.0/10 — a stronger analysis platform now that parser trust, confidence-aware behavior, public API, plugin registration, and HTML output are shipped, though several parser families remain heuristic-heavy.",
        "",
    ]
    return parser_lines


def _format_benchmarks_section(root: str) -> List[str]:
    """Render a benchmark summary section when benchmark artifacts are available."""
    results_path = os.path.join(root, "benchmarks", "results.json")
    expectations_path = os.path.join(root, "benchmarks", "expectations.json")
    if not os.path.isfile(results_path):
        return []

    lines: List[str] = ["## Benchmarks", ""]

    try:
        results = json.loads(_read_text_file(results_path) or "{}")
    except json.JSONDecodeError:
        lines.append("benchmark summary:")
        lines.append("    [status] results.json could not be parsed")
        lines.append("")
        return lines

    expectations: Dict[str, Any] = {}
    if os.path.isfile(expectations_path):
        try:
            expectations = json.loads(_read_text_file(expectations_path) or "{}")
        except json.JSONDecodeError:
            expectations = {}

    repos = results.get("repos") or []
    parser_scores = results.get("parsers") or {}
    threshold_percent = results.get("threshold_percent", "n/a")
    regressions = results.get("regressions") or []
    threshold_violations = results.get("threshold_violations") or []
    status = "within bounds" if not regressions and not threshold_violations else "regression detected"

    lines.append("benchmark summary:")
    lines.append(f"    [status] {status}")
    lines.append(f"    [repos] {len(repos)} benchmark repositories")
    lines.append(f"    [threshold] regression threshold {threshold_percent}%")
    lines.append(f"    [parsers] {len(parser_scores)} parser score buckets")
    if regressions:
        for item in regressions[:5]:
            lines.append(f"    [regression] {item}")
    if threshold_violations:
        for item in threshold_violations[:5]:
            lines.append(f"    [threshold-violation] {item}")

    thresholds = (expectations.get("thresholds") or {}) if isinstance(expectations, dict) else {}
    if thresholds:
        lines.append(f"    [expectations] {len(thresholds)} threshold groups configured")
    lines.append("")
    return lines


def _format_project_tasks_section(root: str) -> List[str]:
    """Render a compact summary of node.tasks.json when present."""
    tasks_path = os.path.join(root, "node.tasks.json")
    if not os.path.isfile(tasks_path):
        return []

    lines: List[str] = ["## Project tasks", ""]
    try:
        payload = json.loads(_read_text_file(tasks_path) or "{}")
    except json.JSONDecodeError:
        lines.append("task summary:")
        lines.append("    [status] node.tasks.json could not be parsed")
        lines.append("")
        return lines

    project = payload.get("project") or {}
    categories = payload.get("categories") or []
    workers = payload.get("workers") or []
    tasks = payload.get("tasks") or []

    status_counts: Dict[str, int] = {}
    for task in tasks:
        status = str((task or {}).get("status") or "unknown")
        status_counts[status] = status_counts.get(status, 0) + 1

    lines.append("task summary:")
    lines.append(f"    [project] {project.get('name', os.path.basename(root))}")
    if project.get("goal"):
        lines.append(f"    [goal] {project.get('goal')}")
    lines.append(f"    [categories] {len(categories)}")
    lines.append(f"    [workers] {len(workers)}")
    lines.append(f"    [tasks] {len(tasks)}")
    for status in sorted(status_counts):
        lines.append(f"    [task-{status}] {status_counts[status]}")
    lines.append("")
    return lines


def _format_docstring_audit_section(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[str]:
    """Render a concise docstring coverage section for PROJECT_SPEC.md."""
    lines: List[str] = ["## Docstring audit", ""]
    missing_by_file: Dict[str, int] = {}
    total_symbols = 0
    total_missing = 0

    for rel_path, report in file_reports:
        rel_posix = rel_path.replace("\\", "/")
        missing = 0
        for item in report.get("defs") or []:
            if item.get("type") in _STRUCTURAL_ITEM_TYPES:
                continue
            total_symbols += 1
            if not item.get("docstring"):
                missing += 1
                total_missing += 1
        if missing:
            missing_by_file[rel_posix] = missing

    if total_symbols == 0:
        lines.append("docstring coverage:")
        lines.append("    [coverage] no checkable symbols were detected")
        lines.append("")
        return lines

    covered = total_symbols - total_missing
    coverage_ratio = covered / total_symbols

    lines.append("docstring coverage:")
    lines.append(f"    [coverage] {coverage_ratio:.1%} ({covered}/{total_symbols})")
    lines.append(f"    [missing] {total_missing}")

    if missing_by_file:
        lines.append("    [top-missing] files with the highest missing-doc counts:")
        for rel_posix, missing_count in sorted(missing_by_file.items(), key=lambda item: (-item[1], item[0]))[:10]:
            lines.append(f"    [missing-file] {rel_posix}: {missing_count}")
    else:
        lines.append("    [status] no missing docstrings detected")
    lines.append("")
    return lines


def _format_missing_docs_section(
    file_reports: List[Tuple[str, Dict[str, Any]]],
    missing_label: str = "docstring: none",
) -> List[str]:
    """Render a compact audit file for symbols with no docstring."""
    lines: List[str] = ["# Missing docstring audit", "", "Generated: missing docstrings extracted from PROJECT_SPEC.md", ""]
    total_missing = 0

    for rel_path, report in file_reports:
        missing_lines: List[str] = []
        for item in report.get("defs", []) or []:
            if not item.get("docstring"):
                if item["type"] in _STRUCTURAL_ITEM_TYPES:
                    continue

                if item["type"] in {"describe", "test"}:
                    sig = f"[{item['type']}] {item.get('signature') or item['name']}"
                else:
                    sig = item.get("signature") or item["name"]
                missing_lines.append(f"    {sig}  «{missing_label}»")

        if not missing_lines:
            continue

        rel_posix = rel_path.replace("\\", "/")
        lines.append(f"structure from {rel_posix}:")
        file_summary = report.get("file_summary")
        if file_summary:
            lines.append(f"    [file-summary] {file_summary}")
        lines.extend(missing_lines)
        lines.append("")
        total_missing += len(missing_lines)

    if total_missing == 0:
        lines.append("No missing docstrings detected.")
        lines.append("")

    lines.append(f"*{total_missing} missing docstring entries indexed · generated by extract_project_spec.py*")
    return lines


def _slugify(text: str) -> str:
    """Return a stable anchor-friendly slug for headings and file ids."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def _html_badge(parser_meta: Dict[str, Any]) -> str:
    """Render a trust badge for the HTML report."""
    trust_level = html.escape(str(parser_meta.get("trust_level") or "unknown"))
    confidence = parser_meta.get("confidence")
    confidence_text = f"{confidence:.2f}" if isinstance(confidence, (int, float)) else "n/a"
    return (
        f'<span class="trust-badge trust-{trust_level}">'
        f'{trust_level} · {confidence_text}'
        "</span>"
    )


def _render_html_report(
    project_name: str,
    generated_at: str,
    root: str,
    folder_lines: List[str],
    file_reports: List[Tuple[str, Dict[str, Any]]],
    parser_trust_lines: List[str],
    relation_lines: List[str],
    flow_lines: List[str],
    api_lines: List[str],
    exposure_lines: Optional[List[str]] = None,
) -> str:
    """Render a self-contained HTML report for structure, trust, relations, and flow."""
    nav_items = [
        ("folder-structure", "Folder structure"),
        ("file-structures", "File structures"),
        ("parser-trust", "Parser trust"),
        ("relations-structure", "Relations"),
        ("flow-structure", "Flow"),
        ("api-endpoints", "API"),
    ]
    if exposure_lines:
        nav_items.append(("feature-exposure", "Feature exposure"))
    nav_items.extend(
        [
            ("semantic-graph", "Semantic graph"),
            ("api-explorer", "API explorer"),
        ]
    )

    nav_html = "".join(
        f'<a href="#{anchor}">{html.escape(label)}</a>' for anchor, label in nav_items
    )

    folder_html = "".join(
        f"<li><code>{html.escape(line)}</code></li>" for line in folder_lines
    )

    try:
        from analysis.semantic_graph import build_openapi_31 as _build_openapi_31  # noqa: PLC0415
        from analysis.semantic_graph import build_semantic_graph as _build_semantic_graph  # noqa: PLC0415
        from analysis.semantic_graph import export_graph_json as _export_graph_json  # noqa: PLC0415

        semantic_graph = _build_semantic_graph(file_reports, root=root)
        graph_payload = _export_graph_json(semantic_graph, project_name=project_name)
        openapi_payload = _build_openapi_31(semantic_graph, project_name=project_name)
    except Exception:
        graph_payload = {
            "schemaVersion": "1.0",
            "project": project_name,
            "meta": {"nodeCount": 0, "edgeCount": 0, "nodeKinds": {}, "edgeKinds": {}},
            "nodes": [],
            "edges": [],
        }
        openapi_payload = {
            "openapi": "3.1.0",
            "info": {"title": f"{project_name} API", "version": "0.1.0"},
            "paths": {},
            "components": {"schemas": {}},
        }

    graph_json = json.dumps(graph_payload, ensure_ascii=False).replace("<", "\\u003c")
    openapi_json = json.dumps(openapi_payload, ensure_ascii=False).replace("<", "\\u003c")

    file_cards: List[str] = []
    for rel_path, report in file_reports:
        parser_meta = report.get("parser") or {}
        file_anchor = f"file-{_slugify(rel_path)}"
        file_summary = html.escape(report.get("file_summary") or "")
        defs_html = []
        for entry in report.get("defs") or []:
            signature = html.escape(entry.get("signature") or entry.get("name") or "")
            doc = html.escape(entry.get("docstring") or "")
            entry_type = html.escape(entry.get("type") or "item")
            prefix = html.escape(_trust_badge_prefix(parser_meta).strip())
            line_bits = []
            if prefix:
                line_bits.append(f'<span class="inline-prefix">{prefix}</span>')
            line_bits.append(f'<span class="entry-type">[{entry_type}]</span>')
            line_bits.append(f"<code>{signature}</code>")
            if doc:
                line_bits.append(f'<span class="entry-doc">{doc}</span>')
            defs_html.append(f"<li>{' '.join(line_bits)}</li>")

        file_cards.append(
            "".join(
                [
                    f'<article class="file-card" id="{file_anchor}">',
                    '<header class="file-card-header">',
                    f'<h3>{html.escape(rel_path)}</h3>',
                    _html_badge(parser_meta),
                    "</header>",
                    f'<p class="file-parser">{html.escape(str(parser_meta.get("module_name") or "unknown"))} '
                    f'· {html.escape(str(parser_meta.get("parser_mode") or "unknown"))}</p>',
                    f'<p class="file-summary">{file_summary or "No top-level file docstring detected"}</p>',
                    f'<ul class="entry-list">{"".join(defs_html) or "<li>No extractable definitions</li>"}</ul>',
                    "</article>",
                ]
            )
        )

    def _section_pre(section_id: str, title: str, lines: List[str]) -> str:
        body = html.escape("\n".join(lines)) if lines else "(no data)"
        return (
            f'<section id="{section_id}"><h2>{html.escape(title)}</h2>'
            f'<pre>{body}</pre></section>'
        )

    exposure_html = ""
    if exposure_lines:
        exposure_html = _section_pre("feature-exposure", "Feature exposure", exposure_lines)
    graph_section_html = (
        '<section id="semantic-graph">'
        '<h2>Semantic graph</h2>'
        '<div class="graph-toolbar">'
        '<label>Min confidence <input id="graph-confidence" type="range" min="0" max="1" step="0.01" value="0"></label>'
        '<label>Kind <select id="graph-kind"><option value="">All kinds</option></select></label>'
        '<label>File type <select id="graph-filetype"><option value="">All file types</option></select></label>'
        '</div>'
        '<div class="graph-layout">'
        '<div class="graph-canvas"><svg id="graph-svg" viewBox="0 0 1200 720" aria-label="Semantic graph visualization">'
        '<g id="graph-panzoom"><g id="graph-links"></g><g id="graph-nodes"></g></g></svg></div>'
        '<aside class="graph-details" id="graph-details"><strong>Node details</strong><p>Select a node to inspect confidence, file, kind, and dependencies.</p></aside>'
        '</div>'
        '</section>'
    )

    api_explorer_html = (
        '<section id="api-explorer">'
        '<h2>API explorer</h2>'
        '<div class="api-layout">'
        '<div class="api-list" id="api-list"></div>'
        '<aside class="api-details" id="api-details"><strong>Endpoint details</strong><p>Select a path to inspect its OpenAPI operation.</p></aside>'
        '</div>'
        '</section>'
    )

    report_script = f"""
<script id=\"graph-data\" type=\"application/json\">{graph_json}</script>
<script id=\"openapi-data\" type=\"application/json\">{openapi_json}</script>
<script>
(function() {{
    const graphData = JSON.parse(document.getElementById('graph-data').textContent);
    const openapiData = JSON.parse(document.getElementById('openapi-data').textContent);
    const nodes = Array.isArray(graphData.nodes) ? graphData.nodes.slice() : [];
    const edges = Array.isArray(graphData.edges) ? graphData.edges.slice() : [];
    const nodeById = new Map(nodes.map((node) => [node.id, node]));
    const outgoing = new Map();
    const incoming = new Map();
    for (const edge of edges) {{
        if (!outgoing.has(edge.source)) outgoing.set(edge.source, []);
        if (!incoming.has(edge.target)) incoming.set(edge.target, []);
        outgoing.get(edge.source).push(edge);
        incoming.get(edge.target).push(edge);
    }}

    const kindSelect = document.getElementById('graph-kind');
    const fileSelect = document.getElementById('graph-filetype');
    const confidenceInput = document.getElementById('graph-confidence');
    const graphSvg = document.getElementById('graph-svg');
    const graphLinks = document.getElementById('graph-links');
    const graphNodes = document.getElementById('graph-nodes');
    const graphDetails = document.getElementById('graph-details');
    const apiList = document.getElementById('api-list');
    const apiDetails = document.getElementById('api-details');

    const kinds = Array.from(new Set(nodes.map((node) => node.kind).filter(Boolean))).sort();
    for (const kind of kinds) {{
        const option = document.createElement('option');
        option.value = kind;
        option.textContent = kind;
        kindSelect.appendChild(option);
    }}
    const fileTypes = Array.from(new Set(nodes.map((node) => {{
        const file = node.file || '';
        const index = file.lastIndexOf('.');
        return index >= 0 ? file.slice(index).toLowerCase() : '(none)';
    }}))).sort();
    for (const fileType of fileTypes) {{
        const option = document.createElement('option');
        option.value = fileType;
        option.textContent = fileType;
        fileSelect.appendChild(option);
    }}

    const state = {{
        translateX: 0,
        translateY: 0,
        scale: 1,
        dragging: false,
        dragStartX: 0,
        dragStartY: 0,
        selectedId: null,
    }};

    function fileTypeOf(node) {{
        const file = node.file || '';
        const index = file.lastIndexOf('.');
        return index >= 0 ? file.slice(index).toLowerCase() : '(none)';
    }}

    function matchesFilters(node) {{
        const minimum = parseFloat(confidenceInput.value || '0');
        if ((Number(node.confidence) || 0) < minimum) return false;
        if (kindSelect.value && node.kind !== kindSelect.value) return false;
        if (fileSelect.value && fileTypeOf(node) !== fileSelect.value) return false;
        return true;
    }}

    function layout(filteredNodes, filteredEdges) {{
        if (!filteredNodes.length) return {{ nodes: new Map(), edges: [] }};
        const positions = new Map();
        const centerX = 600;
        const centerY = 360;
        const radius = Math.max(180, Math.min(300, 80 + filteredNodes.length * 12));
        filteredNodes.forEach((node, index) => {{
            const angle = (index / Math.max(1, filteredNodes.length)) * Math.PI * 2;
            positions.set(node.id, {{
                x: centerX + Math.cos(angle) * radius,
                y: centerY + Math.sin(angle) * radius,
                vx: 0,
                vy: 0,
            }});
        }});
        const nodeSet = new Set(filteredNodes.map((node) => node.id));
        const visibleEdges = filteredEdges.filter((edge) => nodeSet.has(edge.source) && nodeSet.has(edge.target));
        for (let step = 0; step < 90; step += 1) {{
            for (let i = 0; i < filteredNodes.length; i += 1) {{
                const left = positions.get(filteredNodes[i].id);
                for (let j = i + 1; j < filteredNodes.length; j += 1) {{
                    const right = positions.get(filteredNodes[j].id);
                    const dx = left.x - right.x;
                    const dy = left.y - right.y;
                    const distance = Math.max(24, Math.sqrt(dx * dx + dy * dy));
                    const force = 1800 / (distance * distance);
                    const fx = (dx / distance) * force;
                    const fy = (dy / distance) * force;
                    left.vx += fx;
                    left.vy += fy;
                    right.vx -= fx;
                    right.vy -= fy;
                }}
            }}
            for (const edge of visibleEdges) {{
                const source = positions.get(edge.source);
                const target = positions.get(edge.target);
                if (!source || !target) continue;
                const dx = target.x - source.x;
                const dy = target.y - source.y;
                const distance = Math.max(16, Math.sqrt(dx * dx + dy * dy));
                const force = (distance - 150) * 0.003;
                const fx = (dx / distance) * force;
                const fy = (dy / distance) * force;
                source.vx += fx;
                source.vy += fy;
                target.vx -= fx;
                target.vy -= fy;
            }}
            for (const node of filteredNodes) {{
                const point = positions.get(node.id);
                point.vx *= 0.78;
                point.vy *= 0.78;
                point.x = Math.min(1140, Math.max(60, point.x + point.vx));
                point.y = Math.min(660, Math.max(60, point.y + point.vy));
            }}
        }}
        return {{ nodes: positions, edges: visibleEdges }};
    }}

    function nodeLabel(node) {{
        return node.name || node.id;
    }}

    function formatDependencies(node) {{
        const deps = (outgoing.get(node.id) || []).map((edge) => nodeById.get(edge.target)).filter(Boolean);
        if (!deps.length) return '<li>None</li>';
        return deps.map((dep) => `<li>${{dep.name || dep.id}}</li>`).join('');
    }}

    function formatParents(node) {{
        const parents = (incoming.get(node.id) || []).map((edge) => nodeById.get(edge.source)).filter(Boolean);
        if (!parents.length) return '<li>None</li>';
        return parents.map((parent) => `<li>${{parent.name || parent.id}}</li>`).join('');
    }}

    function renderGraph() {{
        const filteredNodes = nodes.filter(matchesFilters);
        const filteredEdges = edges.filter((edge) => nodeById.has(edge.source) && nodeById.has(edge.target));
        const {{ nodes: positions, edges: visibleEdges }} = layout(filteredNodes, filteredEdges);

        graphLinks.innerHTML = '';
        graphNodes.innerHTML = '';

        for (const edge of visibleEdges) {{
            const source = positions.get(edge.source);
            const target = positions.get(edge.target);
            if (!source || !target) continue;
            const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
            line.setAttribute('x1', source.x);
            line.setAttribute('y1', source.y);
            line.setAttribute('x2', target.x);
            line.setAttribute('y2', target.y);
            line.setAttribute('class', 'graph-edge');
            graphLinks.appendChild(line);
        }}

        for (const node of filteredNodes) {{
            const point = positions.get(node.id);
            if (!point) continue;
            const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
            group.setAttribute('class', 'graph-node');
            group.setAttribute('data-id', node.id);
            group.setAttribute('transform', `translate(${{point.x}}, ${{point.y}})`);
            const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
            circle.setAttribute('r', String(node.kind === 'file' ? 14 : 11));
            circle.setAttribute('class', `graph-node-circle kind-${{node.kind.replace(/[^a-z0-9]+/g, '-')}}`);
            group.appendChild(circle);
            const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            text.setAttribute('y', '26');
            text.setAttribute('text-anchor', 'middle');
            text.setAttribute('class', 'graph-node-label');
            text.textContent = nodeLabel(node);
            group.appendChild(text);
            group.addEventListener('click', () => selectNode(node.id));
            graphNodes.appendChild(group);
        }}

        if (state.selectedId && !positions.has(state.selectedId)) {{
            state.selectedId = null;
        }}
        if (state.selectedId) {{
            selectNode(state.selectedId, true);
        }} else if (filteredNodes.length) {{
            selectNode(filteredNodes[0].id, true);
        }} else {{
            graphDetails.innerHTML = '<strong>Node details</strong><p>No nodes match the current filters.</p>';
        }}

        applyViewport();
    }}

    function selectNode(nodeId, preserve = false) {{
        const node = nodeById.get(nodeId);
        if (!node) return;
        state.selectedId = nodeId;
        const deps = (outgoing.get(nodeId) || []).map((edge) => nodeById.get(edge.target)).filter(Boolean);
        const parents = (incoming.get(nodeId) || []).map((edge) => nodeById.get(edge.source)).filter(Boolean);
        graphDetails.innerHTML = `
            <strong>${{node.name || node.id}}</strong>
            <p>Kind: ${{node.kind}}<br>File: ${{node.file || 'n/a'}}<br>Confidence: ${{Number(node.confidence || 0).toFixed(2)}}<br>Parser: ${{node.parser || 'unknown'}}</p>
            <p>Evidence: ${{node.evidence || 'n/a'}}</p>
            <p>Outgoing</p><ul>${{deps.length ? deps.map((dep) => `<li>${{dep.name || dep.id}}</li>`).join('') : '<li>None</li>'}}</ul>
            <p>Incoming</p><ul>${{parents.length ? parents.map((parent) => `<li>${{parent.name || parent.id}}</li>`).join('') : '<li>None</li>'}}</ul>
        `;
        if (!preserve) renderGraph();
    }}

    function applyViewport() {{
        const layer = document.getElementById('graph-panzoom');
        layer.setAttribute('transform', `translate(${{state.translateX}}, ${{state.translateY}}) scale(${{state.scale}})`);
    }}

    graphSvg.addEventListener('wheel', (event) => {{
        event.preventDefault();
        const delta = event.deltaY > 0 ? 0.92 : 1.08;
        state.scale = Math.min(2.6, Math.max(0.4, state.scale * delta));
        applyViewport();
    }}, {{ passive: false }});

    let pointerStart = null;
    graphSvg.addEventListener('pointerdown', (event) => {{
        if (event.target.closest('.graph-node')) return;
        pointerStart = {{ x: event.clientX, y: event.clientY, translateX: state.translateX, translateY: state.translateY }};
        graphSvg.setPointerCapture(event.pointerId);
    }});
    graphSvg.addEventListener('pointermove', (event) => {{
        if (!pointerStart) return;
        state.translateX = pointerStart.translateX + (event.clientX - pointerStart.x);
        state.translateY = pointerStart.translateY + (event.clientY - pointerStart.y);
        applyViewport();
    }});
    graphSvg.addEventListener('pointerup', () => {{ pointerStart = null; }});
    graphSvg.addEventListener('pointerleave', () => {{ pointerStart = null; }});

    confidenceInput.addEventListener('input', renderGraph);
    kindSelect.addEventListener('change', renderGraph);
    fileSelect.addEventListener('change', renderGraph);

    function renderApiExplorer() {{
        const paths = openapiData.paths || {{}};
        const pathEntries = Object.entries(paths).sort(([left], [right]) => left.localeCompare(right));
        if (!pathEntries.length) {{
            apiList.innerHTML = '<p>No OpenAPI paths were exported.</p>';
            return;
        }}
        apiList.innerHTML = pathEntries.map(([path, methods]) => {{
            const operations = Object.entries(methods || {{}}).map(([method, operation]) => {{
                const summary = operation.summary || operation.operationId || '';
                return `<button class="api-operation" data-path="${{path}}" data-method="${{method}}">${{method.toUpperCase()}} ${{path}}${{summary ? ' - ' + summary : ''}}</button>`;
            }}).join('');
            return `<article class="api-path"><h3>${{path}}</h3>${{operations}}</article>`;
        }}).join('');
        apiList.querySelectorAll('.api-operation').forEach((button) => {{
            button.addEventListener('click', () => showApiDetails(button.dataset.path, button.dataset.method));
        }});
        const first = apiList.querySelector('.api-operation');
        if (first) showApiDetails(first.dataset.path, first.dataset.method);
    }}

    function showApiDetails(path, method) {{
        const operation = (((openapiData.paths || {{}})[path] || {{}})[method] || {{}});
        const parameters = Array.isArray(operation.parameters) ? operation.parameters : [];
        const response = ((operation.responses || {{}})['200'] || {{}});
        const confidence = operation['x-confidence'] || 'n/a';
        apiDetails.innerHTML = `
            <strong>${{method.toUpperCase()}} ${{path}}</strong>
            <p>${{operation.summary || operation.operationId || 'No summary available.'}}</p>
            <p>Confidence: ${{confidence}}</p>
            <p>Source: ${{operation['x-source-file'] || 'n/a'}}</p>
            <p>Evidence: ${{operation['x-evidence'] || 'n/a'}}</p>
            <p>Path parameters</p><ul>${{parameters.length ? parameters.map((parameter) => `<li>${{parameter.name}}</li>`).join('') : '<li>None</li>'}}</ul>
            <p>200 response</p><pre>${{JSON.stringify(response, null, 2)}}</pre>
        `;
    }}

    renderGraph();
    renderApiExplorer();
}})();
</script>
"""

    return "".join(
        [
            "<!doctype html>",
            '<html lang="en"><head><meta charset="utf-8">',
            f'<title>{html.escape(project_name)} report</title>',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<style>",
            "body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f4f1ea;color:#1f2430;}",
            ".page{max-width:1200px;margin:0 auto;padding:24px;}",
            ".hero{background:linear-gradient(135deg,#f0d8a8,#d8ecff);padding:24px;border-radius:18px;margin-bottom:20px;}",
            "nav{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0 24px;}",
            "nav a{text-decoration:none;color:#0b4f6c;background:#fff;padding:8px 12px;border-radius:999px;border:1px solid #d5d9e0;}",
            "section{background:#fff;border:1px solid #e2e5ea;border-radius:18px;padding:20px;margin-bottom:20px;}",
            ".file-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;}",
            ".file-card{border:1px solid #e2e5ea;border-radius:14px;padding:16px;background:#fcfcfd;}",
            ".file-card-header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;}",
            ".file-card-header h3{margin:0;font-size:1rem;word-break:break-word;}",
            ".trust-badge{display:inline-block;padding:6px 10px;border-radius:999px;font-size:.8rem;font-weight:600;text-transform:uppercase;}",
            ".trust-high{background:#dff7e5;color:#1b6b39;}",
            ".trust-moderate{background:#fff2cf;color:#8a6116;}",
            ".trust-guarded{background:#ffe0da;color:#9e2e1f;}",
            ".entry-list{padding-left:18px;margin:0;}",
            ".entry-list li{margin:0 0 8px;}",
            ".entry-type{color:#5f6b7a;font-weight:600;}",
            ".entry-doc{display:block;color:#4d5562;margin-top:4px;}",
            ".inline-prefix{display:inline-block;margin-right:6px;font-weight:700;color:#9e2e1f;}",
            ".graph-toolbar{display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:0 0 16px;}",
            ".graph-toolbar label,.graph-toolbar select{font-size:.92rem;}",
            ".graph-toolbar input[type=range]{width:180px;vertical-align:middle;}",
            ".graph-layout,.api-layout{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:16px;}",
            ".graph-canvas{min-height:720px;overflow:hidden;border:1px solid #e2e5ea;border-radius:14px;background:linear-gradient(180deg,#fbfcfe,#f2f7ff);}",
            ".graph-canvas svg{width:100%;height:720px;display:block;cursor:grab;touch-action:none;}",
            ".graph-canvas svg:active{cursor:grabbing;}",
            ".graph-edge{stroke:#9aa7b5;stroke-opacity:.35;stroke-width:1.5;}",
            ".graph-node{cursor:pointer;}",
            ".graph-node-circle{fill:#0b4f6c;stroke:#fff;stroke-width:2;}",
            ".kind-file{fill:#1f6f8b;}",
            ".kind-class{fill:#5d7ba6;}",
            ".kind-function{fill:#4f8f66;}",
            ".kind-method{fill:#4477aa;}",
            ".kind-route{fill:#a05d2e;}",
            ".kind-schema{fill:#7762a8;}",
            ".kind-constant{fill:#9b5f74;}",
            ".kind-module{fill:#5d8c7b;}",
            ".kind-cli-command{fill:#7a6c4a;}",
            ".kind-mcp-tool{fill:#7f6a8a;}",
            ".graph-node-label{font-size:11px;fill:#203040;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round;}",
            ".graph-details,.api-details{border:1px solid #e2e5ea;border-radius:14px;background:#fcfcfd;padding:16px;overflow:auto;}",
            ".api-path{border:1px solid #e2e5ea;border-radius:12px;padding:12px;margin-bottom:12px;background:#fff;}",
            ".api-path h3{margin:0 0 8px;font-size:.98rem;word-break:break-word;}",
            ".api-operation{display:block;width:100%;text-align:left;margin:6px 0;padding:8px 10px;border:1px solid #d5d9e0;border-radius:10px;background:#f7f9fc;cursor:pointer;}",
            ".api-operation:hover{background:#edf4ff;border-color:#9fb6d9;}",
            "pre{white-space:pre-wrap;word-break:break-word;background:#f6f8fb;padding:16px;border-radius:12px;overflow:auto;}",
            "code{font-family:Consolas,monospace;}",
            "</style></head><body><div class=\"page\">",
            f'<header class="hero"><h1>Project Specification: {html.escape(project_name)}</h1><p>Generated: {html.escape(generated_at)}</p></header>',
            f"<nav>{nav_html}</nav>",
            f'<section id="folder-structure"><h2>Folder structure</h2><ul>{folder_html}</ul></section>',
            '<section id="file-structures"><h2>File structures</h2><div class="file-grid">',
            "".join(file_cards),
            "</div></section>",
            graph_section_html,
            api_explorer_html,
            _section_pre("parser-trust", "Parser trust", parser_trust_lines),
            _section_pre("relations-structure", "Relations structure", relation_lines),
            _section_pre("flow-structure", "Flow structure", flow_lines),
            _section_pre("api-endpoints", "API endpoints", api_lines),
            exposure_html,
            report_script,
            "</div></body></html>",
        ]
    )


def _format_relations_section(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[str]:
    """Render the project-wide relations section.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Markdown-ready lines for the relations section, or an empty list.
    """
    lines: List[str] = ["## Relations structure", ""]
    count = 0
    for rel_path, report in file_reports:
        relations = list(report.get("relations") or [])
        if not relations:
            continue
        count += 1
        rel_posix = rel_path.replace("\\", "/")
        lines.append(f"relations from {rel_posix}:")
        for relation in relations:
            lines.append(f"    [{relation['kind']}] {relation['target']}")
        lines.append("")
    if count == 0:
        lines.append("No relations detected.")
        lines.append("")
    return lines


def _format_flow_section(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[str]:
    """Render the project-wide flow section.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Markdown-ready lines for the flow section, or an empty list.
    """
    lines: List[str] = ["## Flow structure", ""]
    count = 0
    for rel_path, report in file_reports:
        flow = list(report.get("flow") or [])
        if not flow:
            continue
        count += 1
        rel_posix = rel_path.replace("\\", "/")
        lines.append(f"flow from {rel_posix}:")
        lines.append(f"    {' -> '.join(item['stage'] for item in flow)}")
        for item in flow:
            lines.append(f"    [{item['stage']}] {', '.join(item['signals'])}")
        lines.append("")
    if count == 0:
        lines.append("No flow stages detected.")
        lines.append("")
    return lines


def _collect_api_methods(file_reports: List[Tuple[str, Dict[str, Any]]]) -> Dict[str, Set[str]]:
    """Collect HTTP methods grouped by API path across all file reports.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Mapping of API path to the set of declared HTTP methods.
    """
    methods_by_path: Dict[str, Set[str]] = {}
    for _, report in file_reports:
        for api in report.get("apis") or []:
            path = str(api.get("path") or "").strip()
            method = str(api.get("method") or "").upper().strip()
            if not path or not method:
                continue
            methods_by_path.setdefault(path, set()).add(method)
    return methods_by_path


def _build_report_index(file_reports: List[Tuple[str, Dict[str, Any]]]) -> Dict[str, Dict[str, Any]]:
    """Build a lookup map from POSIX relative path to report dict.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Mapping of POSIX-style relative paths to their report objects.
    """
    return {
        rel_path.replace("\\", "/"): report
        for rel_path, report in file_reports
    }


def _summarize_core_file_hint(report: Dict[str, Any], fallback: str) -> str:
    """Return the best summary text for a suggested core file.

    @param report: Parsed report for the candidate core file.
    @param fallback: Fallback description to use when no summary exists.
    @returns: Preferred file summary text for the project-focus section.
    """
    summary = str(report.get("file_summary") or "").strip()
    if not summary or summary == "No top-level file docstring detected":
        return fallback
    return summary


def _format_project_focus_section(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[str]:
    """Render the optional project-focus section for public web apps.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Markdown-ready lines for the project-focus section, or an empty list.
    """
    report_by_path = _build_report_index(file_reports)
    top_level_entries = {path.split("/", 1)[0] for path in report_by_path}
    if "public" not in top_level_entries:
        return []

    lines: List[str] = ["## Project focus", "", "focus from repo structure:"]
    lines.append("    [core-root] public/ — primary shipped web application")

    if "server.js" in report_by_path:
        lines.append(
            "    [core-runtime-bridge] server.js — local dev server and API bridge for the public application"
        )

    for root_name, description in _SUPPORTING_ROOT_HINTS:
        if root_name in top_level_entries:
            lines.append(f"    [supporting-root] {root_name}/ — {description}")

    if ".gitignore" in report_by_path:
        lines.append(
            "    [ignored-scope] .gitignore influences which generated, local, or secret files are intentionally excluded"
        )

    for path, fallback in _CORE_PUBLIC_FILE_HINTS:
        report = report_by_path.get(path)
        if not report:
            continue
        summary = _summarize_core_file_hint(report, fallback)
        lines.append(f"    [suggested-core-file] {path} — {summary}")

    lines.append("")
    return lines


def _format_api_context(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[str]:
    """Render contextual API posture notes inferred from the scanned project.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Markdown-ready context lines for the API section, or an empty list.
    """
    report_by_path = _build_report_index(file_reports)
    if "public/index.html" not in report_by_path:
        return []

    lines: List[str] = ["api posture:"]

    api_doc_paths = [path for path in report_by_path if path.startswith("public/api/")]
    api_runtime_paths = [
        path
        for path in api_doc_paths
        if Path(path).suffix.lower() in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php"}
    ]
    if api_doc_paths and not api_runtime_paths:
        lines.append(
            "    [gap] public/api/ is documentation-only; no runtime endpoint provider was detected under public/"
        )

    provider_paths = [
        rel_path.replace("\\", "/")
        for rel_path, report in file_reports
        if report.get("apis")
    ]
    external_provider_paths = [path for path in provider_paths if not path.startswith("public/")]
    if external_provider_paths:
        lines.append(
            "    [runtime-provider] runtime endpoints currently live in "
            + ", ".join(external_provider_paths)
        )

    methods_by_path = _collect_api_methods(file_reports)
    task_methods = methods_by_path.get("/api/tasks", set())
    if task_methods and not ({"POST", "PATCH", "DELETE"} & task_methods):
        lines.append(
            "    [gap] /api/tasks uses a full-payload GET/PUT model; no item-level POST/PATCH/DELETE task endpoints were detected"
        )
    if "/api/registry" not in methods_by_path:
        lines.append(
            "    [gap] no registry endpoint provider was detected; registry management appears file-based"
        )

    machine_contract_paths = [
        path for path in api_doc_paths if Path(path).suffix.lower() in {".json", ".yaml", ".yml"}
    ]
    if not machine_contract_paths:
        lines.append(
            "    [gap] no machine-readable API contract (OpenAPI/JSON) was detected under public/api/"
        )

    return lines


def _format_api_section(
    file_reports: List[Tuple[str, Dict[str, Any]]],
    root: str = "",
) -> List[str]:
    """Render the full API section including context and detected endpoints.

    @param file_reports: Parsed file reports collected during the project scan.
    @param root: Absolute project root used for supplemental surface analysis.
    @returns: Markdown-ready lines for the API section, or an empty list.
    """
    lines: List[str] = ["## API endpoints", ""]
    count = 0
    context_lines = _format_api_context(file_reports)
    if context_lines:
        count += 1
        lines += context_lines
        lines.append("")

    # API surface analysis (MCP, CLI, core-surface suggestions)
    if root:
        surface_lines = api_parser.format_api_surface(file_reports, root)
        if surface_lines:
            count += 1
            lines += surface_lines

    for rel_path, report in file_reports:
        apis = list(report.get("apis") or [])
        if not apis:
            continue
        rel_posix = rel_path.replace("\\", "/")
        if _is_test_rel_path(rel_posix):
            continue
        count += 1
        lines.append(f"api from {rel_posix}:")
        for api in apis:
            lines.append(f"    [{api['kind']}] {api['method']} {api['path']}")
        lines.append("")
    if count == 0:
        lines.append("No API endpoints detected.")
        lines.append("")
    return lines


# ══════════════════════════════════════════════════════════════════════════════
# Project walk
# ══════════════════════════════════════════════════════════════════════════════


def walk_project(
    root: str, gi: GitignoreFilter
) -> List[Tuple[str, str]]:
    """Walk a project tree and collect all non-ignored files.

    @param root: Root directory to scan.
    @param gi: Gitignore filter used to exclude ignored paths.
    @returns: Tuples of absolute path and project-relative path for each included file.
    """
    collected: List[Tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # Pick up .gitignore files in each directory as we descend
        gi.maybe_load(dirpath)
        # Prune directories in-place
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _ALWAYS_SKIP_DIRS
            and not gi.is_ignored(os.path.join(dirpath, d))
        )
        for fname in sorted(filenames):
            if fname in _ALWAYS_SKIP_FILES:
                continue
            abs_path = os.path.join(dirpath, fname)
            if gi.is_ignored(abs_path):
                continue
            rel_path = os.path.relpath(abs_path, root)
            collected.append((abs_path, rel_path))
    return collected


# ══════════════════════════════════════════════════════════════════════════════
# Structure JSON (graph-display compatible)
# ══════════════════════════════════════════════════════════════════════════════


def build_structure_json(
    file_reports: List[Tuple[str, Dict[str, Any]]],
    project_name: str = "Project",
) -> Dict[str, Any]:
    """Build a graph-display-compatible structure from collected file reports.

    The output follows the career/cypher schema used by graph-display:
    rawNodes + rawRelationships + details.

    @param file_reports: Parsed file reports collected during the project scan.
    @param project_name: Display name to assign to the root graph node.
    @returns: Graph-display-compatible structure JSON payload.
    """
    nodes: List[Dict[str, Any]] = []
    relationships: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}
    node_ids: set = set()

    # ── Helper to create a node ───────────────────────────────────────────
    def _add_node(
        node_id: str,
        name: str,
        labels: List[str],
        layer: int,
        parent: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        if node_id in node_ids:
            return
        node_ids.add(node_id)
        props: Dict[str, Any] = {"name": name, "layer": layer}
        if parent:
            props["parent"] = parent
        if extra:
            props.update(extra)
        nodes.append({"id": node_id, "labels": labels, "properties": props})

    def _add_rel(source: str, target: str, rel_type: str) -> None:
        relationships.append({"source": source, "target": target, "type": rel_type})

    # ── Build directory-group (domain) nodes from file paths ──────────────
    dir_layers: Dict[str, int] = {}
    for rel_path, _ in file_reports:
        rel_posix = rel_path.replace("\\", "/")
        parts = rel_posix.split("/")
        for depth in range(len(parts) - 1):
            dir_path = "/".join(parts[: depth + 1])
            if dir_path not in dir_layers:
                dir_layers[dir_path] = depth

    # Root node
    root_id = "root"
    _add_node(root_id, project_name, ["Domain"], 0)
    details[root_id] = {
        "title": project_name,
        "items": [f"<strong>Files:</strong> {len(file_reports)}"],
    }

    # Directory nodes
    for dir_path, depth in sorted(dir_layers.items(), key=lambda x: x[0]):
        dir_id = f"dir:{dir_path}"
        dir_name = dir_path.split("/")[-1]
        parent_path = "/".join(dir_path.split("/")[:-1])
        parent_id = f"dir:{parent_path}" if parent_path and parent_path in dir_layers else root_id
        _add_node(dir_id, dir_name, ["Domain"], depth + 1, parent=parent_id)
        _add_rel(parent_id, dir_id, "HAS_SUBCATEGORY")

    # ── File nodes with relations and flow ────────────────────────────────
    max_dir_layer = max(dir_layers.values(), default=0) + 1
    for rel_path, report in file_reports:
        rel_posix = rel_path.replace("\\", "/")
        file_id = f"file:{rel_posix}"
        file_name = rel_posix.split("/")[-1]
        parent_dir = "/".join(rel_posix.split("/")[:-1])
        parent_id = f"dir:{parent_dir}" if parent_dir and parent_dir in dir_layers else root_id
        file_layer = max_dir_layer + 1

        summary = report.get("file_summary", "")
        defs = report.get("defs", [])
        relations = report.get("relations", [])
        flow = report.get("flow", [])
        parser_meta = report.get("parser") or {}
        completeness = report.get("completeness") or {}
        diagnostics = report.get("diagnostics") or []

        _add_node(
            file_id,
            file_name,
            ["File"],
            file_layer,
            parent=parent_id,
            extra={
                "summary": summary,
                "defCount": len(defs),
                "parserFamily": parser_meta.get("family", ""),
                "formatClass": parser_meta.get("format_class", ""),
                "formatDetail": parser_meta.get("format_detail", ""),
                "parserMode": parser_meta.get("parser_mode", ""),
                "parserTrust": parser_meta.get("trust_level", ""),
                "parserConfidence": parser_meta.get("confidence", 0),
                "completeness": completeness.get("status", "not-applicable"),
            },
        )
        _add_rel(parent_id, file_id, "HAS_FOUNDATION")

        # Detail panel
        items: List[str] = []
        if summary:
            items.append(summary)
        items.append(f"<strong>Definitions:</strong> {len(defs)}")
        if parser_meta:
            items.append(
                "<strong>Parser:</strong> "
                f"{parser_meta.get('module_name', 'unknown')} "
                f"({parser_meta.get('parser_mode', 'unknown')}, trust {parser_meta.get('trust_level', 'unknown')}, "
                f"confidence {parser_meta.get('confidence', 0):.2f})"
            )
            items.append(
                "<strong>Classification:</strong> "
                f"{parser_meta.get('family', 'unknown')} / {parser_meta.get('format_class', 'unknown')} / {parser_meta.get('format_detail', 'unknown')}"
            )
        if completeness and completeness.get("status") != "not-applicable":
            items.append(f"<strong>Completeness:</strong> {completeness.get('status')}")
        if diagnostics:
            items.append(f"<strong>Diagnostics:</strong> {len(diagnostics)} surfaced")
        if relations:
            imports = [r["target"] for r in relations if r["kind"] in ("import", "import-from", "require")]
            if imports:
                items.append(f"<strong>Imports:</strong> {', '.join(imports[:8])}")
        if flow:
            stages = " → ".join(f["stage"] for f in flow)
            items.append(f"<strong>Flow:</strong> {stages}")
        details[file_id] = {"title": rel_posix, "items": items}

        # ── Import/require edges ──────────────────────────────────────────
        for rel in relations:
            target = rel.get("target", "")
            # Only create edges for local relative imports (not npm/stdlib)
            if target.startswith(".") or target.startswith("/"):
                # Resolve relative path
                base_dir = "/".join(rel_posix.split("/")[:-1])
                resolved = os.path.normpath(os.path.join(base_dir, target)).replace("\\", "/")
                # Try with and without common extensions
                target_id = None
                for candidate in (resolved, resolved + ".js", resolved + ".ts", resolved + ".py"):
                    cid = f"file:{candidate}"
                    if cid in node_ids:
                        target_id = cid
                        break
                if target_id:
                    _add_rel(file_id, target_id, "DEVELOPS")

    return {
        "rawNodes": nodes,
        "rawRelationships": relationships,
        "details": details,
        "meta": {
            "walkthroughEnabled": False,
        },
        "configOverrides": {},
    }


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════


def main() -> None:
    """Parse CLI arguments, scan the project, and write all requested outputs."""
    ap = argparse.ArgumentParser(
        description="Extract project structure and function specs to Markdown."
    )
    ap.add_argument(
        "--root", default=None, help="Project root directory"
    )
    ap.add_argument(
        "--output", default=None, help="Output Markdown file"
    )
    ap.add_argument(
        "--no-tree", action="store_true", help="Omit the folder structure section"
    )
    ap.add_argument(
        "--max-depth",
        type=int,
        default=6,
        metavar="N",
        help="Max tree depth (0 = unlimited)",
    )
    ap.add_argument(
        "--missing-doc-label",
        default="docstring: none",
        metavar="LABEL",
        help="Text shown in \u00ab\u00bb for symbols with no docstring (default: 'docstring: none'). Pass '' to suppress.",
    )
    ap.add_argument(
        "--exclude-tests",
        action="store_true",
        help="Omit files under a tests/ directory.",
    )
    ap.add_argument(
        "--exclude-data",
        action="store_true",
        help="Omit JSON/YAML files under a data/ directory.",
    )
    ap.add_argument(
        "--only-exports",
        action="store_true",
        help="Show only exported symbols. Headings and config keys are always shown.",
    )
    ap.add_argument(
        "--verbose",
        action="store_true",
        help="Print per-file definition counts to stderr.",
    )
    ap.add_argument(
        "--no-file-summary",
        action="store_true",
        help="Omit per-file summary lines in the file structures section.",
    )
    ap.add_argument(
        "--no-relations",
        action="store_true",
        help="Omit the relations structure section.",
    )
    ap.add_argument(
        "--no-flow",
        action="store_true",
        help="Omit the flow structure section.",
    )
    ap.add_argument(
        "--no-apis",
        action="store_true",
        help="Omit the API endpoints section.",
    )
    ap.add_argument(
        "--feature-exposure",
        action="store_true",
        help="Include a Feature exposure section (data formats, schemas, connectors).",
    )
    ap.add_argument(
        "--bridge",
        default=None,
        metavar="ROOT2",
        help="Analyse cross-project bridge with a second project root. Implies --feature-exposure.",
    )
    ap.add_argument(
        "--exposure-json",
        default=None,
        metavar="PATH",
        help="Write the feature-exposure report as JSON (for machine consumption).",
    )
    ap.add_argument(
        "--structure-json",
        default=None,
        metavar="PATH",
        help="Write a graph-display-compatible JSON structure file (nodes + links from relations and flow).",
    )
    ap.add_argument(
        "--output-html",
        default=None,
        metavar="PATH",
        help="Write a self-contained HTML report with folder structure, file details, trust badges, relations, flow, and API sections.",
    )
    ap.add_argument(
        "--graph-json",
        default=None,
        metavar="PATH",
        help="Write a semantic graph JSON with typed nodes, typed edges, evidence, and confidence metadata.",
    )
    ap.add_argument(
        "--openapi",
        default=None,
        metavar="PATH",
        help="Write an OpenAPI 3.1 document generated from the canonical semantic model.",
    )
    ap.add_argument(
        "--fail-on-guarded",
        action="store_true",
        help="Exit non-zero when any scanned file is parsed below the confidence threshold of 0.70.",
    )
    ap.add_argument(
        "--docstring-check",
        action="store_true",
        help=(
            "Annotate each symbol with docstring quality. "
            "Flags missing @param / @returns gaps as «incomplete — ...» in PROJECT_SPEC.md."
        ),
    )
    ap.add_argument(
        "--write-missing-docs",
        "--miss-docs",
        action="store_true",
        help="Write PROJECT_DOCS.md (missing docstring audit) alongside PROJECT_SPEC.md. Default: off. Alias: --miss-docs.",
    )
    ap.add_argument(
        "--include-docs-audit",
        action="store_true",
        help="Include a compact docstring audit section directly in PROJECT_SPEC.md.",
    )
    args = ap.parse_args()

    root = os.path.normpath(os.path.abspath(args.root)) if args.root else _default_project_root()
    output_path = (
        os.path.normpath(os.path.abspath(args.output))
        if args.output
        else os.path.join(root, "PROJECT_SPEC.md")
    )
    project_docs_path = os.path.join(os.path.dirname(output_path), _PROJECT_DOCS_BASENAME)

    def _quote_cmd_arg(arg: str) -> str:
        if not arg or any(ch.isspace() for ch in arg) or '"' in arg:
            return '"' + arg.replace('"', '\\"') + '"'
        return arg

    cmd_line = "python " + os.path.abspath(sys.argv[0])
    if len(sys.argv) > 1:
        cmd_line += " " + " ".join(_quote_cmd_arg(arg) for arg in sys.argv[1:])

    print(f"Root   : {root}")
    print(f"Output : {output_path}")

    gi = GitignoreFilter(root, root_only=bool(args.root))
    output_lines: List[str] = []
    folder_lines: List[str] = []

    # ── Header ─────────────────────────────────────────────────────────────
    project_name = os.path.basename(root)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    output_lines += [
        f"# Project Specification: {project_name}",
        f"Generated: {now}",
        f"<!-- To update this file, run: {cmd_line} -->",
        "",
    ]

    # ── Directory tree ──────────────────────────────────────────────────────
    if not args.no_tree:
        output_lines.append("## Folder structure")
        output_lines.append("")
        folder_lines = _build_folder_structure_lines(root, gi, output_path=output_path)
        output_lines += folder_lines
        output_lines += ["", "---", ""]

    files = walk_project(root, gi)
    parsed_count = 0
    missing_label = args.missing_doc_label
    file_reports: List[Tuple[str, Dict[str, Any]]] = []
    file_sections: List[List[str]] = []
    for abs_path, rel_path in files:
        # Skip the output file itself and this script
        if os.path.normpath(abs_path) == output_path:
            continue

        # ── File-level filters ──────────────────────────────────────────
        if os.path.normpath(abs_path) in {
            os.path.normpath(output_path),
            os.path.normpath(project_docs_path),
        }:
            continue
        rel_posix = rel_path.replace("\\", "/")
        ext = Path(abs_path).suffix.lower()
        if args.exclude_tests and (
            rel_posix.startswith("tests/") or "/tests/" in rel_posix
        ):
            continue
        if args.exclude_data and ext in (".json", ".yml", ".yaml") and (
            rel_posix.startswith("data/") or "/data/" in rel_posix
        ):
            continue

        report = parse_file_report(abs_path)
        if getattr(args, "docstring_check", False) and _HAS_DOCSTRING_CHECKER:
            standards = _docstring_checker.load_standards(abs_path)
            quality = _docstring_checker.check_file_report(abs_path, report, standards)
            report = {**report, "quality": quality}
        defs = list(report["defs"])

        if args.verbose:
            print(f"  [{len(defs):3d} defs] {rel_posix}", file=sys.stderr)

        # ── Symbol-level filter ─────────────────────────────────────────
        if args.only_exports and defs:
            keep_types = {"class", "interface", "trait", "enum"}
            defs = [
                d for d in defs
                if d["type"] in keep_types
                or d["type"] == "method"
                or "export" in d.get("signature", "").lower()
                or d["type"] not in ("function", "constant", "method")
            ]
            report = dict(report)
            report["defs"] = defs

        file_reports.append((rel_path, report))
        section = _format_file_section(
            rel_path,
            report,
            missing_label=missing_label,
            include_file_summary=not args.no_file_summary,
        )
        if section:
            file_sections.append(section)
            parsed_count += 1

    project_focus_lines = _format_project_focus_section(file_reports)
    if project_focus_lines:
        output_lines += project_focus_lines
        output_lines += ["---", ""]

    # ── File structures ─────────────────────────────────────────────────────
    output_lines.append("## File Structures")
    output_lines.append("")
    for section in file_sections:
        output_lines += section

    parser_trust_lines = _format_parser_trust_section(file_reports)
    if parser_trust_lines:
        output_lines += ["---", ""]
        output_lines += parser_trust_lines

    benchmark_lines = _format_benchmarks_section(root)
    if benchmark_lines:
        output_lines += ["---", ""]
        output_lines += benchmark_lines

    task_lines = _format_project_tasks_section(root)
    if task_lines:
        output_lines += ["---", ""]
        output_lines += task_lines

    relation_lines: List[str] = []
    if not args.no_relations:
        relation_lines = _format_relations_section(file_reports)
        if relation_lines:
            output_lines += ["---", ""]
            output_lines += relation_lines

    flow_lines: List[str] = []
    if not args.no_flow:
        flow_lines = _format_flow_section(file_reports)
        if flow_lines:
            output_lines += ["---", ""]
            output_lines += flow_lines

    api_lines: List[str] = []
    if not args.no_apis:
        api_lines = _format_api_section(file_reports, root=root)
        if api_lines:
            output_lines += ["---", ""]
            output_lines += api_lines

    include_docs_audit = bool(getattr(args, "include_docs_audit", False))
    if os.path.normcase(os.path.normpath(root)) == os.path.normcase(os.path.normpath(_SCRIPT_DIR)):
        include_docs_audit = True
    if include_docs_audit:
        docs_audit_lines = _format_docstring_audit_section(file_reports)
        if docs_audit_lines:
            output_lines += ["---", ""]
            output_lines += docs_audit_lines

    # ── Feature exposure ────────────────────────────────────────────────────
    include_exposure = args.feature_exposure or args.bridge or args.exposure_json
    exposure_report = None
    exposure_lines: List[str] = []
    if include_exposure:
        exposure_report = feature_exposure.build_exposure(root, file_reports, project_name)
        exposure_lines = feature_exposure.format_exposure_section(exposure_report)
        if exposure_lines:
            output_lines += ["---", ""]
            output_lines += exposure_lines

    # ── Cross-project bridge ────────────────────────────────────────────────
    if args.bridge:
        bridge_root = os.path.normpath(os.path.abspath(args.bridge))
        print(f"Bridge : {bridge_root}")
        gi_b = GitignoreFilter(bridge_root, root_only=True)
        files_b = walk_project(bridge_root, gi_b)
        file_reports_b: List[Tuple[str, Dict[str, Any]]] = []
        for abs_b, rel_b in files_b:
            if os.path.normpath(abs_b) == output_path:
                continue
            report_b = parse_file_report(abs_b)
            file_reports_b.append((rel_b, report_b))
        bridge_name = os.path.basename(bridge_root)
        exposure_b = feature_exposure.build_exposure(bridge_root, file_reports_b, bridge_name)
        bridge_result = feature_exposure.analyze_bridge(exposure_report, exposure_b)
        bridge_lines = feature_exposure.format_bridge_section(bridge_result)
        if bridge_lines:
            output_lines += ["---", ""]
            output_lines += bridge_lines

    # ── Footer ──────────────────────────────────────────────────────────────
    output_lines += [
        "---",
        f"*{parsed_count} files indexed · generated by extract_project_spec.py*",
    ]

    # ── Write output ────────────────────────────────────────────────────────
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(output_lines))

    if args.output_html:
        output_html_path = os.path.normpath(os.path.abspath(args.output_html))
        html_report = _render_html_report(
            project_name,
            now,
            root,
            folder_lines,
            file_reports,
            parser_trust_lines,
            relation_lines,
            flow_lines,
            api_lines,
            exposure_lines=exposure_lines,
        )
        os.makedirs(os.path.dirname(output_html_path), exist_ok=True)
        with open(output_html_path, "w", encoding="utf-8") as fh:
            fh.write(html_report)
        print(f"HTML report -> {output_html_path}")


    if getattr(args, "write_missing_docs", False):
        audit_label = missing_label or "docstring: none"
        os.makedirs(os.path.dirname(project_docs_path), exist_ok=True)
        with open(project_docs_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(_format_missing_docs_section(file_reports, audit_label)))
        print(f"Missing docs audit -> {project_docs_path}")

    print(f"Done - {parsed_count} files indexed -> {output_path}")

    # ── Exposure JSON ───────────────────────────────────────────────────────
    if args.exposure_json and exposure_report:
        ej_path = os.path.normpath(os.path.abspath(args.exposure_json))
        report_out = dict(exposure_report)
        if args.bridge:
            report_out["bridge"] = bridge_result
        os.makedirs(os.path.dirname(ej_path), exist_ok=True)
        with open(ej_path, "w", encoding="utf-8") as fh:
            json.dump(report_out, fh, indent=2, ensure_ascii=False)
        print(f"Exposure JSON -> {ej_path}")

    # ── Structure JSON ──────────────────────────────────────────────────────
    if args.structure_json:
        structure_path = os.path.normpath(os.path.abspath(args.structure_json))
        structure = build_structure_json(file_reports, project_name=project_name)
        os.makedirs(os.path.dirname(structure_path), exist_ok=True)
        with open(structure_path, "w", encoding="utf-8") as fh:
            json.dump(structure, fh, indent=2, ensure_ascii=False)
        print(f"Structure JSON -> {structure_path}")

    # ── Semantic graph JSON export ──────────────────────────────────────────
    _semantic_graph = None
    if getattr(args, "graph_json", None) or getattr(args, "openapi", None):
        from analysis.semantic_graph import build_semantic_graph as _build_sg  # noqa: PLC0415
        _semantic_graph = _build_sg(file_reports, root=root)

    if getattr(args, "graph_json", None) and _semantic_graph:
        from analysis.semantic_graph import export_graph_json as _export_gj  # noqa: PLC0415
        graph_path = os.path.normpath(os.path.abspath(args.graph_json))
        graph_dir = os.path.dirname(graph_path)
        if graph_dir:
            os.makedirs(graph_dir, exist_ok=True)
        with open(graph_path, "w", encoding="utf-8") as fh:
            json.dump(_export_gj(_semantic_graph, project_name=project_name), fh, indent=2, ensure_ascii=False)
        print(f"Semantic graph JSON -> {graph_path}")

    if getattr(args, "openapi", None) and _semantic_graph:
        from analysis.semantic_graph import build_openapi_31 as _build_oa  # noqa: PLC0415
        openapi_path = os.path.normpath(os.path.abspath(args.openapi))
        openapi_dir = os.path.dirname(openapi_path)
        if openapi_dir:
            os.makedirs(openapi_dir, exist_ok=True)
        with open(openapi_path, "w", encoding="utf-8") as fh:
            json.dump(_build_oa(_semantic_graph, project_name=project_name), fh, indent=2, ensure_ascii=False)
        print(f"OpenAPI 3.1 -> {openapi_path}")

    if args.fail_on_guarded:
        flagged = []
        for rel_path, report in file_reports:
            parser_meta = report.get("parser") or {}
            confidence = parser_meta.get("confidence")
            if isinstance(confidence, (int, float)) and confidence < _FAIL_ON_GUARDED_THRESHOLD:
                flagged.append(
                    f"{rel_path} ({parser_meta.get('module_name', 'unknown')} confidence {confidence:.2f})"
                )
        if flagged:
            print("Failing because low-confidence parser results were detected:", file=sys.stderr)
            for item in flagged:
                print(f"  - {item}", file=sys.stderr)
            raise SystemExit(2)


if __name__ == "__main__":
    main()
