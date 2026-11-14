"""Normalization and enrichment helpers for per-file parser reports."""
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false

from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from scanner.report_contracts import FileReport, as_file_report

__all__ = [
    "read_text_file",
    "is_test_rel_path",
    "normalize_report",
]

# Path hint for template-like files and directories.
_TEMPLATE_PATH_RE = re.compile(
    r"(?:^|/)(?:templates?|examples?)(?:/|$)|(?:^|[._-])template(?:[._-]|$)", re.IGNORECASE
)
# Path hint for schema-like files and directories.
_SCHEMA_PATH_RE = re.compile(
    r"(?:^|/)(?:schemas?)(?:/|$)|(?:^|[._-])(?:schema|openapi|swagger)(?:[._-]|$)", re.IGNORECASE
)
# Path hint for task metadata files and directories.
_TASK_METADATA_PATH_RE = re.compile(
    r"(?:^|/)(?:\.tasks|tasks)(?:/|$)|node\.tasks", re.IGNORECASE
)

# Matches a leading JS/TS docblock used as file summary evidence.
_LEADING_DOCBLOCK_RE = re.compile(r"^\ufeff?\s*/\*\*(.*?)\*/", re.DOTALL)
# Matches a leading PHP docblock used as file summary evidence.
_LEADING_PHPDOC_RE = re.compile(r"^\ufeff?\s*(?:<\?php\s*)?/\*\*(.*?)\*/", re.DOTALL)
# Matches a leading CSS comment used as file summary evidence.
_LEADING_CSS_COMMENT_RE = re.compile(r"^\ufeff?\s*/\*\s*(.*?)\s*\*/", re.DOTALL)
# Matches a short leading SQL comment banner used as file summary evidence.
_LEADING_SQL_COMMENT_RE = re.compile(r"^\ufeff?\s*((?:--[^\n]*\n?){1,6})")
# Matches a top-of-file CSV comment used as file summary evidence.
_CSV_COMMENT_RE = re.compile(r"^\ufeff?\s*#\s*(.+)$")

# Matches ES module import statements for relation extraction.
_JS_IMPORT_RE = re.compile(
    r"^\s*import\s+(?:.+?\s+from\s+)?['\"](?P<target>[^'\"]+)['\"]", re.MULTILINE
)
# Matches re-export statements with from-clause targets.
_JS_EXPORT_FROM_RE = re.compile(
    r"^\s*export\s+.+?\s+from\s+['\"](?P<target>[^'\"]+)['\"]", re.MULTILINE
)
# Matches CommonJS require() dependency targets.
_JS_REQUIRE_RE = re.compile(r"require\(\s*['\"](?P<target>[^'\"]+)['\"]\s*\)")
# Matches CSS @import targets including url() variant.
_CSS_IMPORT_RE = re.compile(
    r"@import\s+(?:url\()?['\"](?P<target>[^'\")]+)['\"]", re.IGNORECASE
)
# Matches PHP namespace use-import statements (use Foo\Bar; / use Foo\Bar as Baz;).
_PHP_USE_RE = re.compile(
    r"^\s*use\s+(?:function\s+|const\s+)?(?P<target>[\w\\]+(?:\\[\w]+)*)\s*(?:as\s+\w+)?\s*;",
    re.MULTILINE,
)
# Matches PHP require/include file-dependency statements.
_PHP_REQUIRE_RE = re.compile(
    r"\b(?:require_once|require|include_once|include)\s+(?:__DIR__\s*\.\s*)?['\"](?P<target>[^'\"]+)['\"]",
    re.MULTILINE,
)
# Matches Java and Kotlin import statements.
_JVM_IMPORT_RE = re.compile(
    r"^\s*import\s+(?:static\s+)?(?P<target>[A-Za-z_][\w.]*)\s*;?",
    re.MULTILINE,
)
# Matches HTML script/link/img asset references by src or href.
_HTML_ASSET_RE = re.compile(
    r"<(?:script|img)\b[^>]*\bsrc\s*=\s*['\"](?P<src>[^'\"]+)['\"]|"
    r"<link\b[^>]*\bhref\s*=\s*['\"](?P<href>[^'\"]+)['\"]",
    re.IGNORECASE,
)
# Matches YAML summary-like fields for one-line file description extraction.
_YAML_SUMMARY_RE = re.compile(
    r"^(?P<key>title|name|description|summary)\s*:\s*(?P<value>.+)$",
    re.MULTILINE | re.IGNORECASE,
)
# Matches Express/Koa route provider calls with method and path.
_JS_EXPRESS_ROUTE_RE = re.compile(
    r"""(?:app|router|server)\s*\.\s*(get|post|put|delete|patch|all)\s*\(\s*['\"`]([^'\"`\s]{1,200})['\"`]""",
    re.IGNORECASE,
)
# Matches raw pathname/path guards that indicate an HTTP endpoint.
_JS_PATH_GUARD_RE = re.compile(
    r"""(?:pathname|path)\s*===?\s*['\"`](/[^'\"`\s]{1,200})['\"`]""", re.IGNORECASE
)
# Matches explicit HTTP method guards inside JS request handlers.
_JS_REQUEST_METHOD_RE = re.compile(
    r"""(?:req|request)\.method\s*===?\s*['\"`](GET|POST|PUT|PATCH|DELETE|OPTIONS|HEAD)['\"`]""",
    re.IGNORECASE,
)
# Matches Python decorated route providers such as Flask/FastAPI style.
_PY_ROUTE_RE = re.compile(
    r"""@(?:\w+)\s*\.\s*(route|get|post|put|delete|patch)\s*\(\s*['\"]([^'\"]{1,200})['\"]""",
    re.IGNORECASE,
)

# Keyword groups used to infer high-level flow stages from symbol names.
_FLOW_STAGE_RULES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("input", ("read", "load", "fetch", "discover", "scan", "open")),
    ("transform", ("parse", "normalize", "validate", "build", "compute",
                   "format", "collect", "infer", "extract", "generate", "summarize", "summarise")),
    ("state", ("write", "save", "persist", "store", "cache", "sync", "update", "set")),
    ("output", ("render", "send", "display", "export", "serve", "emit")),
)


def _flow_verb(name: str) -> str:
    """Return the first snake_case or camelCase word from a callable name."""
    first = name.split("_", 1)[0]
    match = re.match(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+", first)
    return match.group(0).lower() if match else ""


def _matches_flow_verb(word: str, verb: str) -> bool:
    """Match a whole verb or common inflection, never a substring."""
    inflections = {verb, verb + "s", verb + "ed", verb + "ing"}
    if verb.endswith("e"):
        inflections.update({verb[:-1] + "ed", verb[:-1] + "ing"})
    if verb in {"set", "scan", "format", "emit"}:
        inflections.update({verb + verb[-1] + "ed", verb + verb[-1] + "ing"})
    if verb == "write":
        inflections.add("written")
    return word in inflections



def compact_text(text: str, limit: int = 200) -> str:
    """Collapse whitespace and truncate text to a fixed character limit."""
    clean = " ".join((text or "").split())
    return clean[:limit]


def normalize_file_summary_text(text: str) -> str:
    """Normalize a module docstring so it becomes a clean file summary."""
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
    return compact_text("\n".join(lines))


def docblock_summary(raw: str) -> str:
    """Extract the first narrative paragraph from a block comment body."""
    lines: List[str] = []
    for raw_line in raw.splitlines():
        line = raw_line.strip().lstrip("*").strip()
        if line.startswith("@") or (not line and lines):
            break
        if line:
            lines.append(line)
    return compact_text(" ".join(lines))


def normalize_summary_from_mapping(data: Any) -> str:
    """Build a one-line summary from common mapping keys."""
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
        return compact_text(f"{title} - {description}")
    return compact_text(title or description)


def read_text_file(abs_path: str) -> str:
    """Read a text file as UTF-8 with replacement semantics."""
    try:
        with open(abs_path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def first_def(defs: List[Dict[str, Any]], types: Set[str]) -> Optional[Dict[str, Any]]:
    """Return the first parsed definition whose type matches a given set."""
    for item in defs:
        if item.get("type") in types:
            return item
    return None


def extract_python_module_docstring(content: str) -> str:
    """Extract a module docstring from Python source without building a full AST."""
    try:
        tokens = tokenize.generate_tokens(io.StringIO(content).readline)
        for tok in tokens:
            if tok.type in (
                tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT,
                tokenize.INDENT, tokenize.DEDENT,
            ):
                continue
            if tok.type == tokenize.STRING:
                try:
                    value = ast.literal_eval(tok.string)
                except (SyntaxError, ValueError):
                    return ""
                return value if isinstance(value, str) else ""
            return ""
    except (tokenize.TokenError, SyntaxError):
        return ""
    return ""


def extract_file_summary(abs_path: str, defs: List[Dict[str, Any]], content: Optional[str] = None) -> str:
    """Infer a short file summary from content and parsed definitions."""
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = read_text_file(abs_path)
    if not content:
        return ""
    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        match = _LEADING_DOCBLOCK_RE.match(content)
        return docblock_summary(match.group(1)) if match else ""
    if ext == ".py":
        return normalize_file_summary_text(extract_python_module_docstring(content))
    if ext in {".php"}:
        match = _LEADING_PHPDOC_RE.match(content)
        return docblock_summary(match.group(1)) if match else ""
    if ext in {".md", ".markdown"}:
        frontmatter = first_def(defs, {"frontmatter"})
        if frontmatter and frontmatter.get("docstring"):
            return compact_text(frontmatter["docstring"])
        heading = first_def(defs, {"heading-1", "heading-2"})
        return compact_text(heading.get("name", "")) if heading else ""
    if ext in {".html", ".htm"}:
        meta = next((d for d in defs if d.get("type") == "meta" and d.get("docstring")), None)
        if meta:
            return compact_text(meta["docstring"])
        title = first_def(defs, {"title", "heading-1"})
        return compact_text(title.get("name", "")) if title else ""
    if ext in {".css", ".scss", ".sass"}:
        match = _LEADING_CSS_COMMENT_RE.match(content)
        if match:
            summary = compact_text(match.group(1).replace("=", " ").replace("-", " "))
            if len(summary.split()) >= 3:
                return summary
        section = first_def(defs, {"section"})
        if section:
            candidate = compact_text(section.get("name", ""))
            if len(candidate.split()) >= 3:
                return candidate
        return ""
    if ext == ".json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return ""
        return normalize_summary_from_mapping(data)
    if ext in {".yml", ".yaml"}:
        fields: Dict[str, str] = {}
        for match in _YAML_SUMMARY_RE.finditer(content):
            key = match.group("key").lower()
            fields.setdefault(key, match.group("value").strip().strip('"\''))
        return normalize_summary_from_mapping(fields)
    if ext in {".csv", ".tsv"}:
        match = _CSV_COMMENT_RE.match(content)
        return compact_text(match.group(1)) if match else ""
    if ext == ".sql":
        match = _LEADING_SQL_COMMENT_RE.match(content)
        if not match:
            return ""
        sql_lines = [
            line[2:].strip()
            for line in match.group(1).splitlines()
            if line.strip().startswith("--")
        ]
        return compact_text(" ".join(sql_lines))
    return ""


def dedupe_named_entries(entries: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Deduplicate relation-like entries while preserving order."""
    seen: Set[Tuple[str, str]] = set()
    deduped: List[Dict[str, str]] = []
    for entry in entries:
        key = (entry.get("kind", ""), entry.get("target", ""))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entry)
    return deduped


def extract_relations(abs_path: str, content: Optional[str] = None) -> List[Dict[str, str]]:
    """Extract import and asset relations declared within a file."""
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = read_text_file(abs_path)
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
                target = f"{relative}{module}" if module else relative or "(relative)"
                entries.append({"kind": "import-from", "target": target})
    elif ext in {".css", ".scss", ".sass"}:
        for match in _CSS_IMPORT_RE.finditer(content):
            entries.append({"kind": "import", "target": match.group("target")})
    elif ext in {".html", ".htm"}:
        for match in _HTML_ASSET_RE.finditer(content):
            target = match.group("src") or match.group("href")
            if target:
                entries.append({"kind": "asset", "target": target})
    elif ext == ".php":
        for match in _PHP_USE_RE.finditer(content):
            entries.append({"kind": "import", "target": match.group("target")})
        for match in _PHP_REQUIRE_RE.finditer(content):
            entries.append({"kind": "require", "target": match.group("target")})
    elif ext in {".java"}:
        for match in _JVM_IMPORT_RE.finditer(content):
            entries.append({"kind": "import", "target": match.group("target")})
    elif ext in {".kt", ".kts"}:
        for match in _JVM_IMPORT_RE.finditer(content):
            entries.append({"kind": "import", "target": match.group("target")})
    return dedupe_named_entries(entries)


def looks_like_http_endpoint(path_value: str) -> bool:
    """Return True when a path string looks like a documented HTTP endpoint."""
    return path_value == "/health" or path_value.startswith("/api")


def extract_braced_block(content: str, open_brace_index: int) -> str:
    """Return a balanced brace-delimited block from source text."""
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


def extract_js_guarded_routes(content: str) -> List[Dict[str, str]]:
    """Extract raw Node or worker routes guarded by path and method checks."""
    entries: List[Dict[str, str]] = []
    for match in _JS_PATH_GUARD_RE.finditer(content):
        path_value = match.group(1)
        if not looks_like_http_endpoint(path_value):
            continue
        line_end = content.find("\n", match.end())
        if line_end == -1:
            line_end = len(content)
        header_slice = content[match.start() : line_end]
        methods = [m.upper() for m in _JS_REQUEST_METHOD_RE.findall(header_slice)]
        if not methods:
            search_end = min(len(content), match.end() + 200)
            open_brace_index = content.find("{", match.end(), search_end)
            if open_brace_index != -1:
                block = extract_braced_block(content, open_brace_index)
                methods = [m.upper() for m in _JS_REQUEST_METHOD_RE.findall(block)]
        if not methods:
            methods = ["GET"]
        for method in methods:
            entries.append({"method": method, "path": path_value, "kind": "route"})
    return entries


def string_values_from_ast(node: ast.AST) -> List[str]:
    """Return string literal values from a simple AST node shape."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values: List[str] = []
        for item in node.elts:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                values.append(item.value)
        return values
    return []


def extract_python_decorated_routes(content: str) -> List[Dict[str, str]]:
    """Extract Python HTTP routes from decorator calls using the AST."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []
    entries: List[Dict[str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            if not isinstance(decorator.func, ast.Attribute):
                continue
            route_kind = decorator.func.attr.lower()
            if route_kind not in {"route", "get", "post", "put", "delete", "patch"}:
                continue
            if not decorator.args:
                continue
            path_values = string_values_from_ast(decorator.args[0])
            if not path_values:
                continue
            path_ = path_values[0]
            if not looks_like_http_endpoint(path_):
                continue
            methods = [route_kind.upper()]
            if route_kind == "route":
                methods = []
                for kw in decorator.keywords:
                    if kw.arg == "methods":
                        methods = [v.upper() for v in string_values_from_ast(kw.value)]
                        break
                if not methods:
                    methods = ["GET"]
            for method in methods:
                entries.append({"method": method, "path": path_, "kind": "route"})
    return entries


def is_test_rel_path(rel_path: str) -> bool:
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


def extract_apis(abs_path: str, content: Optional[str] = None) -> List[Dict[str, str]]:
    """Detect provider-defined HTTP endpoints declared in a file."""
    ext = Path(abs_path).suffix.lower()
    if content is None:
        content = read_text_file(abs_path)
    if not content:
        return []
    entries: List[Dict[str, str]] = []
    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        for m in _JS_EXPRESS_ROUTE_RE.finditer(content):
            path_ = m.group(2)
            if looks_like_http_endpoint(path_):
                entries.append({"method": m.group(1).upper(), "path": path_, "kind": "route"})
        entries.extend(extract_js_guarded_routes(content))
    elif ext == ".py":
        ast_entries = extract_python_decorated_routes(content)
        if ast_entries:
            entries.extend(ast_entries)
        else:
            for m in _PY_ROUTE_RE.finditer(content):
                method = "GET" if m.group(1).lower() == "route" else m.group(1).upper()
                path_ = m.group(2)
                if looks_like_http_endpoint(path_):
                    entries.append({"method": method, "path": path_, "kind": "route"})
    seen: Set[Tuple[str, str]] = set()
    result: List[Dict[str, str]] = []
    for e in entries:
        key = (e["method"], e["path"])
        if key not in seen:
            seen.add(key)
            result.append(e)
    return result


def infer_flow(defs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Infer one flow stage per public, non-nested callable from its leading verb."""
    signals: Dict[str, List[str]] = {stage: [] for stage, _ in _FLOW_STAGE_RULES}
    for item in defs:
        name = str(item.get("name") or "")
        if (item.get("type") not in {"function", "method"} or not name
                or name.startswith("_") or item.get("nested")
                or any(part.startswith("_") for part in str(item.get("parent") or "").split(".") if part)):
            continue
        verb = _flow_verb(name)
        for stage, keywords in _FLOW_STAGE_RULES:
            if any(_matches_flow_verb(verb, keyword) for keyword in keywords):
                if name not in signals[stage]:
                    signals[stage].append(name)
                break
    return [{"stage": stage, "signals": signals[stage][:4]}
            for stage, _ in _FLOW_STAGE_RULES if signals[stage]]


def normalize_report(abs_path: str, raw: Any) -> FileReport:
    """Normalize parser output into the standard per-file report shape."""
    if isinstance(raw, dict):
        defs = list(raw.get("defs") or [])
        file_summary = compact_text(raw.get("file_summary") or "")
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
        shared_content = read_text_file(abs_path)
    if not file_summary:
        file_summary = extract_file_summary(abs_path, defs, content=shared_content)
    if not relations:
        relations = extract_relations(abs_path, content=shared_content)
    # Without a project root, only the filename is reliable: an ancestor of
    # the project itself may be named "tests" or "spec".
    if is_test_rel_path(abs_path.replace("\\", "/").rsplit("/", 1)[-1]):
        flow = []
    elif not flow:
        flow = infer_flow(defs)
    apis = extract_apis(abs_path, content=shared_content)

    return as_file_report(
        {
            "defs": defs,
            "file_summary": file_summary,
            "relations": relations,
            "flow": flow,
            "apis": apis,
            "calls": calls,
            "parser": {},
            "diagnostics": [],
            "completeness": {
                "status": "not-applicable",
                "criteria": [],
                "notes": [],
            },
        }
    )
