"""Parser registry and runtime-facing scanner accessors."""
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false

from __future__ import annotations

import importlib
import os
import sys
from typing import Any, Dict, FrozenSet, List, Optional

from scanner import trust_policy as _trust_policy

# Resolve project-local parser/analysis module paths.
_SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PARSERS_DIR = os.path.join(_SCRIPT_DIR, "parsers")
_ANALYSIS_DIR = os.path.join(_SCRIPT_DIR, "analysis")
for _p in (_PARSERS_DIR, _ANALYSIS_DIR, _SCRIPT_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_docstring_checker = None  # type: ignore
_has_docstring_checker = False
_docstring_checker_loaded = False

# Maps file extensions to parser module names for dispatch.
_EXT_MAP: Dict[str, str] = {}
# Static metadata keyed by parser module name from the declarative registry.
_PARSER_SPECS: Dict[str, Dict[str, Any]] = {}
# In-process cache of imported parser modules keyed by module name.
_PARSER_CACHE: Dict[str, Any] = {}

# Item types representing structural or non-code entities that cannot carry docstrings.
_STRUCTURAL_ITEM_TYPES: FrozenSet[str] = frozenset(
    {
        "selector",
        "css-variable",
        "mixin",
        "css-function",
        "section",
        "meta",
        "title",
        "heading-1",
        "heading-2",
        "heading-3",
        "heading-4",
        "heading-5",
        "heading-6",
        "frontmatter",
        "json-key",
        "json-array",
        "yaml-key",
        "yaml-job",
        "csv-column",
        "csv-comment",
        "notebook-code-cell",
        "notebook-markdown-cell",
        "notebook-metadata",
        "test",
        "note",
    }
)
# File extensions for which a missing module-level docstring is noteworthy.
_CODE_DOC_TYPES: FrozenSet[str] = frozenset(
    {
        ".py",
        ".js",
        ".ts",
        ".jsx",
        ".tsx",
        ".mjs",
        ".cjs",
        ".php",
        ".kt",
        ".kts",
        ".java",
    }
)

# Companion audit filename for the missing-docstring report.
_PROJECT_DOCS_BASENAME = "PROJECT_DOCS.md"
# Minimum parser confidence required when --fail-on-guarded is active.
_FAIL_ON_GUARDED_THRESHOLD: float = _trust_policy.FAIL_ON_GUARDED_THRESHOLD


__all__ = [
    "register_parser",
    "has_docstring_checker",
    "docstring_checker_module",
    "code_doc_types",
    "structural_item_types",
    "fail_on_guarded_threshold",
    "parser_specs",
    "parser_spec_metadata",
    "project_docs_basename",
    "script_dir",
]


def register_parser(
    extensions: List[str],
    module_name: str,
    spec: Dict[str, Any],
) -> None:
    """Register a parser module and the file extensions it handles."""
    normalized_exts = sorted({ext.lower() for ext in extensions})
    # Re-registration replaces this module's extension list. A later plugin
    # may claim an extension; keep both dispatch and metadata in agreement.
    for ext, owner in list(_EXT_MAP.items()):
        if owner == module_name and ext not in normalized_exts:
            del _EXT_MAP[ext]
    for ext in normalized_exts:
        previous = _EXT_MAP.get(ext)
        if previous and previous != module_name and previous in _PARSER_SPECS:
            prior = dict(_PARSER_SPECS[previous])
            prior["extensions"] = [item for item in prior.get("extensions", []) if item != ext]
            _PARSER_SPECS[previous] = prior
        _EXT_MAP[ext] = module_name
    _PARSER_SPECS[module_name] = {**spec, "extensions": normalized_exts}


register_parser(
    [".ipynb"],
    "ipynb_parser",
    {
        "source": "parsers/ipynb_parser.py",
        "family": "notebook",
        "format_class": "notebook",
        "format_detail": "jupyter",
        "parser_mode": "json+ast",
        "trust_level": "high",
        "confidence": 0.89,
        "summary": (
            "Jupyter notebook parser that indexes cells, metadata, markdown headings, "
            "and Python symbols discovered inside code cells."
        ),
    },
)
register_parser(
    [".kt", ".kts"],
    "kotlin_parser",
    {
        "source": "parsers/kotlin_parser.py",
        "family": "code",
        "format_class": "script",
        "format_detail": "kotlin",
        "parser_mode": "regex",
        "trust_level": "moderate",
        "confidence": 0.79,
        "summary": (
            "Kotlin parser that extracts packages, classes, functions, and constants "
            "with lightweight KDoc summary recovery."
        ),
    },
)
register_parser(
    [".java"],
    "java_parser",
    {
        "source": "parsers/java_parser.py",
        "family": "code",
        "format_class": "script",
        "format_detail": "java",
        "parser_mode": "regex",
        "trust_level": "moderate",
        "confidence": 0.80,
        "summary": (
            "Java parser that extracts package declarations, types, methods, and constants "
            "using resilient source-pattern scanning."
        ),
    },
)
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
        "summary": (
            "AST-backed JS/TS parser powered by Babel syntax analysis with support for modern "
            "class fields, optional chaining, and nested destructuring."
        ),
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
        "summary": (
            "Statement-pattern parser for SQL DDL with reliable named object capture on "
            "conventional syntax."
        ),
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
        "summary": (
            "Structured YAML parser when PyYAML is installed, with regex fallback kept for portability."
        ),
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
        "summary": (
            "Heading and front-matter parser for Markdown with predictable structural extraction."
        ),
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
        "summary": (
            "CSV/TSV parser that uses delimiter sniffing and header extraction for tabular files."
        ),
    },
)


def has_docstring_checker() -> bool:
    """Return whether the optional docstring checker module is available."""
    return bool(docstring_checker_module() is not None)


def docstring_checker_module() -> Any:
    """Return the imported docstring checker module, or None when unavailable."""
    global _docstring_checker_loaded, _docstring_checker, _has_docstring_checker
    if not _docstring_checker_loaded:
        try:
            _docstring_checker = importlib.import_module("docstring.docstring_checker")
            _has_docstring_checker = True
        except ImportError:
            _docstring_checker = None
            _has_docstring_checker = False
        _docstring_checker_loaded = True
    return _docstring_checker


def code_doc_types() -> FrozenSet[str]:
    """Return code file extensions where missing module docstrings are noteworthy."""
    return _CODE_DOC_TYPES


def structural_item_types() -> FrozenSet[str]:
    """Return item types treated as structural/non-docstring-bearing entries."""
    return _STRUCTURAL_ITEM_TYPES


def fail_on_guarded_threshold() -> float:
    """Return the minimum confidence threshold used by fail-on-guarded checks."""
    return float(_FAIL_ON_GUARDED_THRESHOLD)


def parser_specs() -> Dict[str, Dict[str, Any]]:
    """Return a shallow copy of parser registry metadata keyed by module name."""
    return dict(_PARSER_SPECS)


def ext_map_ref() -> Dict[str, str]:
    """Return the live extension-to-parser registry mapping."""
    return _EXT_MAP


def parser_specs_ref() -> Dict[str, Dict[str, Any]]:
    """Return the live parser spec registry mapping."""
    return _PARSER_SPECS


def parser_cache_ref() -> Dict[str, Any]:
    """Return the live parser import cache mapping."""
    return _PARSER_CACHE


def script_dir() -> str:
    """Return the project script directory used for runtime-relative lookups."""
    return _SCRIPT_DIR


def project_docs_basename() -> str:
    """Return the default missing-docs companion filename."""
    return _PROJECT_DOCS_BASENAME


def _get_parser(module_name: str) -> Optional[Any]:
    """Import and cache a parser module by name."""
    if module_name not in _PARSER_CACHE:
        try:
            _PARSER_CACHE[module_name] = importlib.import_module(module_name)
        except ImportError as exc:
            print(f"  [warn] Cannot import {module_name}: {exc}", file=sys.stderr)
            _PARSER_CACHE[module_name] = None
    return _PARSER_CACHE[module_name]


def get_parser(module_name: str) -> Optional[Any]:
    """Public wrapper for parser module loading and cache access."""
    return _get_parser(module_name)


def _parser_spec_metadata(module_name: str) -> Dict[str, Any]:
    """Return parser registry metadata for a parser module."""
    parser_module = _get_parser(module_name)
    meta = _trust_policy.enrich_parser_metadata(
        module_name,
        _PARSER_SPECS.get(module_name, {}),
        _SCRIPT_DIR,
        parser_module=parser_module,
    )
    meta["module_name"] = module_name
    return meta


def parser_spec_metadata(module_name: str) -> Dict[str, Any]:
    """Return parser metadata for one parser module with runtime adjustments."""
    return _parser_spec_metadata(module_name)


def parser_spec_metadata_internal(module_name: str) -> Dict[str, Any]:
    """Public wrapper exposing internal enriched parser metadata."""
    return _parser_spec_metadata(module_name)
