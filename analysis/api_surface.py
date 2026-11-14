"""API surface detection for map_project.

Supplements HTTP route detection with MCP tool discovery, CLI entry-point
detection, and core-surface suggestions for projects without exposed APIs.

Tags emitted
------------
[cli]               CLI entry point (argparse, click, process.argv …)
[mcp-tool]          MCP tool definition
[mcp-import]        MCP SDK imported but no tools defined yet
[no-http-routes]    No HTTP route handlers detected
[no-mcp-tools]      No MCP tool definitions detected
[candidate]         Core function surface suitable for API/MCP wrapping
[suggest-mcp]       Recommendation to add MCP tool layer
[suggest-http]      Recommendation to add HTTP server layer
[suggest-contract]  Recommendation to add OpenAPI/JSON contract
"""

import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any, Dict, List, Set

from analysis.utils import read_text, to_posix
from scanner.report_contracts import FileReport

# ── MCP detection patterns ────────────────────────────────────────────────────

_PY_MCP_IMPORT_RE = re.compile(
    r"""(?:^|\n)\s*(?:import|from)\s+(?:mcp|modelcontextprotocol)\b""",
)
_PY_MCP_TOOL_DECO_RE = re.compile(
    r"""@\s*\w+\s*\.\s*(?:tool|list_tools)\s*\(""",
)
_JS_MCP_REQUIRE_RE = re.compile(
    r"""(?:require|import)\s*\(?[^)]*@modelcontextprotocol""",
)
_JS_MCP_TOOL_CALL_RE = re.compile(
    r"""server\s*\.\s*tool\s*\(\s*['"`]([^'"`]+)['"`]""",
)

# ── CLI detection patterns ────────────────────────────────────────────────────

_PY_ARGPARSE_RE = re.compile(r"argparse\.ArgumentParser")
_PY_CLICK_RE = re.compile(r"@click\.\w+|click\.command|click\.group")
_PY_TYPER_RE = re.compile(r"typer\.\w+")
_PY_MAIN_GUARD_RE = re.compile(r"""if\s+__name__\s*==\s*['"]__main__['"]""")
_JS_PROCESS_ARGV_RE = re.compile(r"process\.argv")

# ── Helpers ───────────────────────────────────────────────────────────────────

# Source file extensions considered when scoring API and MCP candidates.
_CODE_EXTS: Set[str] = {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".php"}


def _rel_path_from_report(report: FileReport) -> str:
    """Return a project-relative POSIX path from a typed file report."""
    return to_posix(str(report.get("path") or "").lstrip("./"))


def detect_mcp_tools(
    root: str,
    file_reports: List[FileReport],
) -> List[Dict[str, str]]:
    """Return MCP tool and MCP import entries found across the project.

    @param root: Absolute project root used to resolve relative file paths.
    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Tagged MCP discovery entries in scan order.
    """
    results: List[Dict[str, str]] = []
    for _report in file_reports:
        rel_posix = _rel_path_from_report(_report)
        if not rel_posix:
            continue
        abs_path = os.path.join(root, rel_posix)
        ext = Path(abs_path).suffix.lower()
        if ext not in _CODE_EXTS:
            continue
        content = read_text(abs_path)
        if not content:
            continue

        if ext == ".py":
            if not _PY_MCP_IMPORT_RE.search(content):
                continue
            tool_hits = list(_PY_MCP_TOOL_DECO_RE.finditer(content))
            if tool_hits:
                for _ in tool_hits:
                    results.append(
                        {"file": rel_posix, "kind": "mcp-tool", "name": "(decorator)"}
                    )
            else:
                results.append(
                    {"file": rel_posix, "kind": "mcp-import", "name": "mcp"}
                )

        elif ext in {".js", ".ts", ".mjs", ".cjs"}:
            if not _JS_MCP_REQUIRE_RE.search(content):
                continue
            tool_hits = list(_JS_MCP_TOOL_CALL_RE.finditer(content))
            if tool_hits:
                for match in tool_hits:
                    results.append(
                        {"file": rel_posix, "kind": "mcp-tool", "name": match.group(1)}
                    )
            else:
                results.append(
                    {"file": rel_posix, "kind": "mcp-import", "name": "@modelcontextprotocol"}
                )

    return results


def _declared_cli_paths(root: str) -> Set[str]:
    """Read public executable declarations from Python and npm manifests."""
    paths: Set[str] = set()
    try:
        with open(os.path.join(root, "pyproject.toml"), "rb") as handle:
            project = tomllib.load(handle).get("project", {})
        for group in ("scripts", "gui-scripts"):
            for entry in (project.get(group) or {}).values():
                module = str(entry).split(":", 1)[0].strip().replace(".", "/")
                if module:
                    paths.update({module + ".py", module + "/__init__.py"})
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        with open(os.path.join(root, "package.json"), encoding="utf-8") as handle:
            bin_field = json.load(handle).get("bin", {})
        entries = bin_field.values() if isinstance(bin_field, dict) else [bin_field]
        for entry in entries:
            if isinstance(entry, str):
                paths.add(entry.replace("\\", "/").removeprefix("./"))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return paths


def _is_internal_cli_helper(rel_posix: str) -> bool:
    """Identify conventionally internal scripts unless a manifest exposes them."""
    path = Path(rel_posix)
    name = path.stem.lower()
    return (_is_internal_parser_helper(rel_posix) or name.startswith("_")
            or name.endswith(("_helper", "-helper")) or _is_benchmark_file(rel_posix))


def detect_cli_entries(
    root: str,
    file_reports: List[FileReport],
) -> List[Dict[str, str]]:
    """Return CLI entry-point entries found across the project.

    @param root: Absolute project root used to resolve relative file paths.
    @param file_reports: Parsed file reports collected during the project scan.
    @returns: CLI discovery entries describing the detected entry-point kind.
    """
    results: List[Dict[str, str]] = []
    declared = _declared_cli_paths(root)
    for _report in file_reports:
        rel_posix = _rel_path_from_report(_report)
        if not rel_posix:
            continue
        abs_path = os.path.join(root, rel_posix)
        ext = Path(abs_path).suffix.lower()
        if ext not in _CODE_EXTS:
            continue
        if _is_test_file(rel_posix):
            continue
        if _is_internal_cli_helper(rel_posix) and rel_posix not in declared:
            continue
        content = read_text(abs_path)
        if not content:
            continue

        result_count = len(results)
        if ext == ".py":
            if _PY_ARGPARSE_RE.search(content):
                results.append({"file": rel_posix, "kind": "cli-argparse"})
            elif _PY_CLICK_RE.search(content):
                results.append({"file": rel_posix, "kind": "cli-click"})
            elif _PY_TYPER_RE.search(content):
                results.append({"file": rel_posix, "kind": "cli-typer"})
            elif _PY_MAIN_GUARD_RE.search(content):
                results.append({"file": rel_posix, "kind": "cli-main-guard"})

        elif ext in {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}:
            if _JS_PROCESS_ARGV_RE.search(content):
                results.append({"file": rel_posix, "kind": "cli-argv"})

        if len(results) == result_count and rel_posix in declared:
            results.append({"file": rel_posix, "kind": "cli-declared"})

    return results


def _pick_public_names(callable_defs: List[Dict[str, Any]], limit: int = 8) -> List[str]:
    """Return distinct public callable names up to the requested limit."""
    result: List[str] = []
    for entry in callable_defs:
        name = str(entry.get("name") or "")
        if name and not name.startswith("_") and name not in result:
            result.append(name)
            if len(result) >= limit:
                break
    return result


def _is_test_file(rel_posix: str) -> bool:
    """Return True when a relative path points to a test file.

    @param rel_posix: Project-relative path using forward slashes.
    @returns: True when the path matches known test directory or filename patterns.
    """
    parts = rel_posix.lower().split("/")
    if any(part in {"tests", "test", "__tests__", "spec"} for part in parts):
        return True
    basename = parts[-1] if parts else ""
    return (
        basename.startswith("test_")
        or basename.endswith(".test.js")
        or basename.endswith(".spec.js")
        or basename.endswith(".test.ts")
        or basename.endswith(".spec.ts")
    )


def _is_vendor_or_minified(rel_posix: str) -> bool:
    """Return True for vendored or minified files that should be skipped.

    @param rel_posix: Project-relative path using forward slashes.
    @returns: True when the file looks vendored, minified, or third-party.
    """
    basename = rel_posix.rsplit("/", 1)[-1].lower()
    return (
        ".min." in basename
        or basename.startswith("vendor")
        or "/vendor/" in rel_posix.lower()
        or "/node_modules/" in rel_posix.lower()
    )


def _is_internal_parser_helper(rel_posix: str) -> bool:
    """Return True for internal parser-side helper scripts not meant as public API.

    @param rel_posix: Project-relative path using forward slashes.
    @returns: True when the file is a JS helper under the parsers directory.
    """
    rel_lower = rel_posix.lower().lstrip("./")
    if not rel_lower.startswith("parsers/"):
        return False
    suffix = Path(rel_lower).suffix.lower()
    return suffix in {".js", ".mjs", ".cjs"}


def _is_benchmark_file(rel_posix: str) -> bool:
    """Return True for benchmark harness files that should not be suggested as APIs.

    @param rel_posix: Project-relative path using forward slashes.
    @returns: True when the file lives under the benchmarks directory.
    """
    rel_lower = rel_posix.lower().lstrip("./")
    return rel_lower.startswith("benchmarks/")


def identify_core_surface(
    file_reports: List[FileReport],
) -> List[Dict[str, Any]]:
    """Identify files with high-value callable surface suitable for API/MCP exposure.

    Scores files by callable def count, data-flow stage presence, and
    import fan-in. Returns the top candidates sorted by score.

    @param file_reports: Parsed file reports collected during the project scan.
    @returns: Ranked candidate file entries suitable for API or MCP wrapping.
    """
    import_fan_in: Dict[str, int] = {}
    for report in file_reports:
        for rel in report.get("relations") or []:
            target = str(rel.get("target", "")).lstrip("./").replace("\\", "/")
            if target:
                import_fan_in[target] = import_fan_in.get(target, 0) + 1

    candidates: List[Dict[str, Any]] = []
    for report in file_reports:
        rel_posix = _rel_path_from_report(report)
        if not rel_posix:
            continue
        ext = Path(rel_posix).suffix.lower()
        if ext not in _CODE_EXTS:
            continue
        if (
            _is_test_file(rel_posix)
            or _is_vendor_or_minified(rel_posix)
            or _is_internal_parser_helper(rel_posix)
            or _is_benchmark_file(rel_posix)
            or report.get("apis")
        ):
            continue

        defs = report.get("defs") or []
        flow = report.get("flow") or []
        callable_defs = [entry for entry in defs
                         if entry.get("type") in {"function", "method"}
                         and entry.get("name") and not str(entry["name"]).startswith("_")
                         and not entry.get("nested")
                         and not any(part.startswith("_") for part in str(entry.get("parent") or "").split(".") if part)]
        if not callable_defs:
            continue

        def_score = min(len(callable_defs), 10)
        flow_score = min(len(flow), 4) * 2
        fan_in = 0
        for target_key, count in import_fan_in.items():
            if rel_posix.endswith(target_key) or target_key in rel_posix:
                fan_in = max(fan_in, count)
        total_score = def_score + flow_score + fan_in
        if total_score < 2:
            continue

        candidates.append(
            {
                "file": rel_posix,
                "functions": _pick_public_names(callable_defs)[:8],
                "score": total_score,
                "def_count": len(callable_defs),
                "has_flow": bool(flow),
                "fan_in": fan_in,
            }
        )

    candidates.sort(key=lambda candidate: candidate["score"], reverse=True)
    return candidates[:6]


# Human-readable labels for CLI entry-point kinds detected in source files.
_CLI_KIND_LABELS: Dict[str, str] = {
    "cli-declared": "manifest entry point",
    "cli-argparse": "argparse CLI",
    "cli-click": "click CLI",
    "cli-typer": "typer CLI",
    "cli-main-guard": "script entry (__main__)",
    "cli-argv": "process.argv CLI",
}


def format_api_surface(
    file_reports: List[FileReport],
    root: str,
    *,
    include_mcp: bool = False,
) -> List[str]:
    """Build tagged lines describing the project's API surface.

    Covers CLI entry points, core-surface suggestions, and optionally MCP tools.

    @param file_reports: Parsed file reports collected during the project scan.
    @param root: Absolute project root used to resolve file contents when needed.
    @returns: Markdown-ready tagged lines for the API surface section.
    """
    lines: List[str] = []
    has_http_apis = any(
        (r[1].get("apis") if isinstance(r, tuple) else r.get("apis"))
        for r in file_reports
    )
    mcp_tools = detect_mcp_tools(root, file_reports) if include_mcp else []
    mcp_tool_entries = [entry for entry in mcp_tools if entry["kind"] == "mcp-tool"]
    cli_entries = detect_cli_entries(root, file_reports)
    core_surface = identify_core_surface(file_reports)

    if cli_entries:
        lines.append("cli entry points:")
        for entry in cli_entries:
            label = _CLI_KIND_LABELS.get(entry["kind"], "CLI")
            lines.append(f"    [cli] {entry['file']} — {label}")
        lines.append("")

    if include_mcp:
        if mcp_tool_entries:
            by_file: Dict[str, List[str]] = {}
            for entry in mcp_tool_entries:
                by_file.setdefault(entry["file"], []).append(entry["name"])
            lines.append("mcp tools:")
            for file_name, tools in by_file.items():
                lines.append(f"    [mcp-tool] {file_name}: {', '.join(tools)}")
            lines.append("")
        elif mcp_tools:
            files = sorted({entry["file"] for entry in mcp_tools})
            lines.append("mcp status:")
            lines.append(
                f"    [mcp-import] MCP SDK imported in {', '.join(files)} but no tool definitions detected"
            )
            lines.append("")

    if not has_http_apis and (not include_mcp or not mcp_tool_entries):
        lines.append("api surface:")
        lines.append("    [no-http-routes] no HTTP route handlers detected")
        if include_mcp:
            lines.append("    [no-mcp-tools] no MCP tool definitions detected")
        lines.append("")

    if core_surface:
        lines.append("core surface candidates for API exposure:")
        for entry in core_surface:
            funcs = ", ".join(entry["functions"][:5])
            overflow = len(entry["functions"]) - 5
            if overflow > 0:
                funcs += f" (+{overflow} more)"
            lines.append(f"    [candidate] {entry['file']}: {funcs}")
        lines.append("")

    suggestions: List[str] = []
    if include_mcp and not mcp_tool_entries and core_surface:
        suggestions.append(
            "    [suggest-mcp] wrap core functions with MCP SDK tool decorators for agent integration"
        )
    if not has_http_apis and core_surface:
        suggestions.append(
            f"    [suggest-http] expose core functions via HTTP server; start with {core_surface[0]['file']}"
        )
    has_openapi = any(
        "openapi" in _rel_path_from_report(report).lower()
        or "swagger" in _rel_path_from_report(report).lower()
        for report in file_reports
    )
    if not has_openapi and (has_http_apis or core_surface):
        suggestions.append(
            "    [suggest-contract] add an OpenAPI/JSON schema to document the API surface"
        )
    if suggestions:
        lines.append("automation suggestions:")
        lines += suggestions
        lines.append("")

    return lines
