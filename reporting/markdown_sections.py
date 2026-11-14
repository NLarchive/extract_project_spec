"""Markdown section builders extracted from app orchestrator."""
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false, reportUnknownParameterType=false, reportUnknownLambdaType=false, reportPrivateUsage=false, reportUnnecessaryCast=false

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Set, Tuple, cast

from scanner import registry as _registry
from scanner import report_normalize as _report_normalize
from scanner.report_contracts import FileReport

# Canonical core public file hints used by the project focus formatter.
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
# Supporting root-level directory hints used by the project focus formatter.
_SUPPORTING_ROOT_HINTS: Tuple[Tuple[str, str], ...] = (
    ("tests", "validation and regression coverage"),
    ("tools", "deployment, worker, and maintenance support"),
    (".github", "CI/CD automation"),
    ("docs", "supporting documentation"),
)

# Fixture files validate parser behavior and should not affect documentation coverage KPIs.
_AUDIT_SKIP_PREFIXES: Tuple[str, ...] = ("benchmarks/fixtures/",)

__all__ = [
    "FileSectionOptions",
    "trust_badge_prefix",
    "format_file_section",
    "format_parser_trust_section",
    "format_benchmarks_section",
    "format_project_tasks_section",
    "format_docstring_audit_section",
    "format_missing_docs_section",
    "format_relations_section",
    "format_flow_section",
    "collect_api_methods",
    "build_report_index",
    "summarize_core_file_hint",
    "format_project_focus_section",
    "format_api_context",
    "format_api_section",
]


@dataclass(frozen=True)
class FileSectionOptions:
    """High-level knobs for formatting one file structure block."""

    fail_threshold: Optional[float] = None
    has_docstring_checker: Optional[bool] = None
    format_quality_label: Optional[Callable[[Dict[str, Any], str], str]] = None
    code_doc_types: Optional[FrozenSet[str]] = None
    structural_item_types: Optional[FrozenSet[str]] = None
    missing_label: str = "docstring: none"
    include_file_summary: bool = True


def _resolve_threshold(fail_threshold: Optional[float]) -> float:
    """Resolve fail-on-guarded threshold from explicit arg or registry default."""
    if fail_threshold is not None:
        return float(fail_threshold)
    return float(_registry.fail_on_guarded_threshold())


def _resolve_docstring_quality_formatter(
    has_docstring_checker: Optional[bool],
    format_quality_label: Optional[Callable[[Dict[str, Any], str], str]],
) -> Tuple[bool, Optional[Callable[[Dict[str, Any], str], str]]]:
    """Resolve docstring checker availability and quality label formatter."""
    checker_module = _registry.docstring_checker_module()
    checker_enabled = bool(_registry.has_docstring_checker())
    if has_docstring_checker is not None:
        checker_enabled = bool(has_docstring_checker)
    if format_quality_label is not None:
        return checker_enabled, format_quality_label
    if checker_enabled and checker_module is not None:
        return checker_enabled, cast(Callable[[Dict[str, Any], str], str], checker_module.format_quality_label)
    return checker_enabled, None


def _resolve_code_doc_types(code_doc_types: Optional[FrozenSet[str]]) -> FrozenSet[str]:
    """Resolve code extensions where missing file-level docs are noteworthy."""
    if code_doc_types is not None:
        return code_doc_types
    return cast(FrozenSet[str], _registry.code_doc_types())


def _resolve_structural_item_types(
    structural_item_types: Optional[FrozenSet[str]],
) -> FrozenSet[str]:
    """Resolve structural item kinds that should not require docstrings."""
    if structural_item_types is not None:
        return structural_item_types
    return cast(FrozenSet[str], _registry.structural_item_types())


def _as_dict(value: Any) -> Dict[str, Any]:
    """Return a dictionary view for dynamic report payload values."""
    if isinstance(value, dict):
        return cast(Dict[str, Any], value)
    return {}


def _as_defs_list(value: Any) -> List[Dict[str, Any]]:
    """Return a list of definition-like dictionary items."""
    if not isinstance(value, list):
        return []
    items: List[Any] = value
    return [cast(Dict[str, Any], item) for item in items if isinstance(item, dict)]


def _iter_file_reports(file_reports: List[Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Return (rel_path, report) tuples from typed or legacy file-report lists."""
    pairs: List[Tuple[str, Dict[str, Any]]] = []
    for item in file_reports:
        if isinstance(item, tuple) and len(item) == 2:
            rel_path, report = item
            pairs.append((str(rel_path), _as_dict(report)))
            continue
        report = _as_dict(item)
        rel_path = str(report.get("path") or "")
        if not rel_path:
            continue
        pairs.append((rel_path, report))
    return pairs


def _is_audit_exempt(rel_path: str) -> bool:
    """Return True when a file path should be excluded from docstring auditing."""
    rel_posix = rel_path.replace("\\", "/")
    return any(rel_posix.startswith(prefix) for prefix in _AUDIT_SKIP_PREFIXES)


def _fmt_doc(doc: str, missing_label: str = "", quality_label: str = "") -> str:
    """Return a truncated single-line annotation for a symbol docstring."""
    effective_label = quality_label or missing_label
    if not doc:
        return f"  «{effective_label}»" if effective_label else ""
    if quality_label:
        clean = " ".join(doc.split())
        return f"  «{clean[:100]} ⚠ {quality_label}»"
    clean = " ".join(doc.split())
    return f"  «{clean[:120]}»"


def _trust_badge_prefix(parser_meta: Dict[str, Any], fail_on_guarded_threshold: float) -> str:
    """Return an inline trust badge prefix for non-high-confidence parsers."""
    trust_level = str(parser_meta.get("trust_level") or "")
    confidence = parser_meta.get("confidence")
    if trust_level in {"guarded", "moderate"} or (
        isinstance(confidence, (int, float)) and confidence < fail_on_guarded_threshold
    ):
        return f"[trust-{trust_level or 'unknown'}] "
    return ""


def trust_badge_prefix(
    parser_meta: Dict[str, Any],
    *,
    fail_threshold: Optional[float] = None,
) -> str:
    """Return an inline trust badge prefix based on current runtime trust policy."""
    threshold = _resolve_threshold(fail_threshold)
    return _trust_badge_prefix(parser_meta, float(threshold))


def format_file_section(
    rel_path: str,
    defs_or_report: Any,
    *,
    options: Optional[FileSectionOptions] = None,
) -> List[str]:
    """Render the file-structure block for one parsed file."""
    resolved_options = options or FileSectionOptions()

    checker_enabled, checker_formatter = _resolve_docstring_quality_formatter(
        resolved_options.has_docstring_checker,
        resolved_options.format_quality_label,
    )
    resolved_code_doc_types = _resolve_code_doc_types(resolved_options.code_doc_types)
    resolved_structural_item_types = _resolve_structural_item_types(
        resolved_options.structural_item_types
    )
    fail_on_guarded_threshold = _resolve_threshold(resolved_options.fail_threshold)

    # Narrow optionals after default resolution for downstream indexing/checks.
    resolved_code_doc_types = cast(FrozenSet[str], resolved_code_doc_types)
    resolved_structural_item_types = cast(FrozenSet[str], resolved_structural_item_types)
    fail_on_guarded_threshold = cast(float, fail_on_guarded_threshold)
    checker_enabled = bool(checker_enabled)

    rel_posix = rel_path.replace("\\", "/")
    if isinstance(defs_or_report, dict):
        report = _as_dict(defs_or_report)
        defs = _as_defs_list(report.get("defs"))
        file_summary = str(report.get("file_summary") or "")
        quality_map = cast(Dict[Any, Any], _as_dict(report.get("quality")))
        parser_meta = _as_dict(report.get("parser"))
    else:
        defs = _as_defs_list(defs_or_report)
        file_summary = ""
        quality_map: Dict[Any, Any] = {}
        parser_meta: Dict[str, Any] = {}

    def _ql(d: Dict[str, Any]) -> str:
        if not quality_map or not checker_enabled or checker_formatter is None:
            return ""
        q = quality_map.get((d.get("name", ""), int(d.get("line", 0))), {})
        return checker_formatter(q, resolved_options.missing_label) if q else ""

    if not defs and not file_summary:
        return [f"structure from {rel_posix}:  (no extractable definitions)", ""]

    lines: List[str] = []
    lines.append(f"structure from {rel_posix}:")
    trust_prefix = _trust_badge_prefix(parser_meta, fail_on_guarded_threshold)
    if resolved_options.include_file_summary:
        if file_summary:
            lines.append(f"    [file-summary] {file_summary}")
        elif defs and Path(rel_path).suffix.lower() in resolved_code_doc_types:
            lines.append("    [file-summary] No top-level file docstring detected")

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

    for c in constants:
        lines.append(
            f"    {trust_prefix}{c['signature']}"
            f"{_fmt_doc(c['docstring'], resolved_options.missing_label, _ql(c))}"
        )

    for cls in classes:
        lines.append(
            f"    {trust_prefix}{cls['signature']}"
            f"{_fmt_doc(cls['docstring'], resolved_options.missing_label, _ql(cls))}:"
        )
        cls_methods = [m for m in methods if m["parent"] == cls["name"]]
        for m in cls_methods:
            lines.append(
                f"        {trust_prefix}{m['signature']}"
                f"{_fmt_doc(m['docstring'], resolved_options.missing_label, _ql(m))}"
            )
        lines.append("")

    for fn in functions:
        lines.append(
            f"    {trust_prefix}{fn['signature']}"
            f"{_fmt_doc(fn['docstring'], resolved_options.missing_label, _ql(fn))}"
        )

    for item in other:
        tag = f"[{item['type']}]"
        item_label = "" if item["type"] in resolved_structural_item_types else resolved_options.missing_label
        doc = _fmt_doc(item["docstring"], item_label, _ql(item))
        if item["type"] in {"describe", "test"}:
            sig = item["name"]
        else:
            sig = item.get("signature") or item["name"]
        lines.append(f"    {trust_prefix}{tag} {sig}{doc}")

    lines.append("")
    return lines


def format_parser_trust_section(
    file_reports: List[FileReport],
) -> List[str]:
    """Render parser trust, diagnostics posture, and roadmap notes."""
    parser_specs = cast(Dict[str, Dict[str, Any]], _registry.parser_specs())
    parser_spec_metadata_getter = cast(
        Callable[[str], Dict[str, Any]], _registry.parser_spec_metadata
    )

    parser_lines: List[str] = ["## Parser trust", "", "per parser:"]
    for module_name in sorted(parser_specs):
        meta = parser_spec_metadata_getter(module_name)
        confidence = meta.get("confidence")
        confidence_text = f"{confidence:.2f}" if isinstance(confidence, (int, float)) else "n/a"
        confidence_source = str(meta.get("confidence_source") or "static")
        capability = _as_dict(meta.get("capability"))
        capability_state = "fallback" if capability.get("warning") else "primary"
        parser_lines.append(
            "    "
            f"[trust-{meta.get('trust_level', 'unknown')}] {meta.get('source', module_name)} - "
            f"{meta.get('summary', '')} Mode: {meta.get('parser_mode', 'unknown')}; "
            f"capability {capability_state}; confidence {confidence_text} ({confidence_source}; "
            f"{meta.get('confidence_label', 'fallback')}, n={meta.get('benchmark_sample_size', 0)}, "
            f"measured={meta.get('benchmark_date') or 'unavailable'})."
            + (" Evidence warning: " + "; ".join(meta.get("benchmark_warnings") or []) if meta.get("benchmark_warnings") else "")
        )

    warning_count = 0
    error_count = 0
    partial_count = 0
    capability_warning_count = 0
    for _, report in _iter_file_reports(cast(List[Any], file_reports)):
        diagnostics = _as_defs_list(report.get("diagnostics"))
        for diagnostic in diagnostics:
            if diagnostic.get("level") == "warning":
                warning_count += 1
                if "fallback" in str(diagnostic.get("code") or ""):
                    capability_warning_count += 1
            elif diagnostic.get("level") == "error":
                error_count += 1
        completeness = _as_dict(report.get("completeness"))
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
    unsupported_by_ext: Dict[str, int] = {}
    unsupported_paths: List[str] = []
    for rel_path, report in _iter_file_reports(cast(List[Any], file_reports)):
        parser_meta = _as_dict(report.get("parser"))
        module_name = str(parser_meta.get("module_name") or "").strip()
        if not module_name:
            unsupported_files += 1
            ext = os.path.splitext(rel_path)[1].lower() or "(no-extension)"
            unsupported_by_ext[ext] = unsupported_by_ext.get(ext, 0) + 1
            unsupported_paths.append(rel_path)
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
        mode = str(parser_meta.get("parser_mode") or "unknown")
        if row["mode"] != mode:
            row["mode"] = "mixed"
        trust = str(parser_meta.get("trust_level") or "unknown")
        trust_rank = {"unknown": 0, "low": 0, "guarded": 1, "moderate": 2, "high": 3}
        if trust_rank.get(trust, 0) < trust_rank.get(row["trust"], 0):
            row["trust"] = trust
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
        f"    [capability] {capability_warning_count} warnings were triggered by runtime parser fallback capabilities.",
        f"    [completeness] {partial_count} files are currently marked partial by JSON, YAML, or template completeness gates.",
        f"    [unsupported] {unsupported_files} files used unsupported extensions and were excluded from parser coverage metrics.",
    ]

    if unsupported_by_ext:
        parser_lines.append("    [unsupported-detail] extension breakdown:")
        for ext, count in sorted(unsupported_by_ext.items(), key=lambda item: (-item[1], item[0])):
            parser_lines.append(f"      - {ext}: {count} files")
        parser_lines.append("    [unsupported-samples] representative unsupported paths:")
        for path in sorted(unsupported_paths)[:10]:
            parser_lines.append(f"      - {path}")

    parser_lines += [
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
        "    [score] 8.0/10 - a stronger analysis platform now that parser trust, confidence-aware behavior, public API, plugin registration, and HTML output are shipped, though several parser families remain heuristic-heavy.",
        "",
    ]
    return parser_lines


def format_benchmarks_section(
    root: str,
) -> List[str]:
    """Render a benchmark summary section when benchmark artifacts are available."""
    read_text_file = _report_normalize.read_text_file

    results_path = os.path.join(root, "benchmarks", "results.json")
    expectations_path = os.path.join(root, "benchmarks", "expectations.json")
    if not os.path.isfile(results_path):
        return []

    lines: List[str] = ["## Benchmarks", ""]

    try:
        results = json.loads(read_text_file(results_path) or "{}")
    except json.JSONDecodeError:
        lines.append("benchmark summary:")
        lines.append("    [status] results.json could not be parsed")
        lines.append("")
        return lines

    expectations: Dict[str, Any] = {}
    if os.path.isfile(expectations_path):
        try:
            expectations = json.loads(read_text_file(expectations_path) or "{}")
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

    thresholds = expectations.get("thresholds") or {}
    if thresholds:
        lines.append(f"    [expectations] {len(thresholds)} threshold groups configured")
    lines.append("")
    return lines


def format_project_tasks_section(
    root: str,
) -> List[str]:
    """Render a compact summary of node.tasks.json when present."""
    read_text_file = _report_normalize.read_text_file

    tasks_path = os.path.join(root, "node.tasks.json")
    if not os.path.isfile(tasks_path):
        return []

    lines: List[str] = ["## Project tasks", ""]
    try:
        payload = json.loads(read_text_file(tasks_path) or "{}")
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
    from scanner.task_validation import validate_task_graph

    warnings = validate_task_graph(payload, root)
    for warning in warnings[:10]:
        lines.append(f"    [task-warning] {warning}")
    if len(warnings) > 10:
        lines.append(f"    [task-warning] {len(warnings) - 10} more warnings omitted")
    lines.append("")
    return lines


def format_docstring_audit_section(
    file_reports: List[FileReport],
    *,
    structural_item_types: Optional[FrozenSet[str]] = None,
) -> List[str]:
    """Render a concise docstring coverage section for PROJECT_SPEC.md."""
    resolved_structural_item_types = _resolve_structural_item_types(structural_item_types)

    lines: List[str] = ["## Docstring audit", ""]
    missing_by_file: Dict[str, int] = {}
    total_symbols = 0
    total_missing = 0

    audited_reports = [
        (rel_path, report)
        for rel_path, report in _iter_file_reports(cast(List[Any], file_reports))
        if not _is_audit_exempt(rel_path)
    ]

    for rel_path, report in audited_reports:
        rel_posix = rel_path.replace("\\", "/")
        missing = 0
        for item in _as_defs_list(report.get("defs")):
            if item.get("type") in resolved_structural_item_types:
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


def format_missing_docs_section(
    file_reports: List[FileReport],
    *,
    missing_label: str = "docstring: none",
    structural_item_types: Optional[FrozenSet[str]] = None,
) -> List[str]:
    """Render a compact audit file for symbols with no docstring."""
    resolved_structural_item_types = _resolve_structural_item_types(structural_item_types)

    lines: List[str] = ["# Missing docstring audit", "", "Generated: missing docstrings extracted from PROJECT_SPEC.md", ""]
    total_missing = 0

    audited_reports = [
        (rel_path, report)
        for rel_path, report in _iter_file_reports(cast(List[Any], file_reports))
        if not _is_audit_exempt(rel_path)
    ]

    for rel_path, report in audited_reports:
        missing_lines: List[str] = []
        for item in _as_defs_list(report.get("defs", [])):
            if not item.get("docstring"):
                if item["type"] in resolved_structural_item_types:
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

    lines.append(f"*{total_missing} missing docstring entries indexed · generated by map_project*")
    return lines


def format_relations_section(file_reports: List[FileReport]) -> List[str]:
    """Render the project-wide relations section."""
    lines: List[str] = ["## Relations structure", ""]
    count = 0
    for rel_path, report in _iter_file_reports(cast(List[Any], file_reports)):
        relations = _as_defs_list(report.get("relations"))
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


def format_flow_section(file_reports: List[FileReport]) -> List[str]:
    """Render the project-wide flow section."""
    lines: List[str] = ["## Flow structure", ""]
    count = 0
    for rel_path, report in _iter_file_reports(cast(List[Any], file_reports)):
        if _report_normalize.is_test_rel_path(rel_path):
            continue
        flow = _as_defs_list(report.get("flow"))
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


def collect_api_methods(file_reports: List[FileReport]) -> Dict[str, Set[str]]:
    """Collect HTTP methods grouped by API path across all file reports."""
    methods_by_path: Dict[str, Set[str]] = {}
    for _, report in _iter_file_reports(cast(List[Any], file_reports)):
        for api in _as_defs_list(report.get("apis")):
            path = str(api.get("path") or "").strip()
            method = str(api.get("method") or "").upper().strip()
            if not path or not method:
                continue
            methods_by_path.setdefault(path, set()).add(method)
    return methods_by_path


def build_report_index(file_reports: List[FileReport]) -> Dict[str, Dict[str, Any]]:
    """Build a lookup map from POSIX relative path to report dict."""
    return {
        rel_path.replace("\\", "/"): report
        for rel_path, report in _iter_file_reports(cast(List[Any], file_reports))
    }


def summarize_core_file_hint(report: Dict[str, Any], fallback: str) -> str:
    """Return the best summary text for a suggested core file."""
    summary = str(report.get("file_summary") or "").strip()
    if not summary or summary == "No top-level file docstring detected":
        return fallback
    return summary


def format_project_focus_section(
    file_reports: List[FileReport],
    *,
    supporting_root_hints: Tuple[Tuple[str, str], ...] = _SUPPORTING_ROOT_HINTS,
    core_public_file_hints: Tuple[Tuple[str, str], ...] = _CORE_PUBLIC_FILE_HINTS,
) -> List[str]:
    """Render the optional project-focus section for public web apps."""
    report_by_path = build_report_index(file_reports)
    top_level_entries = {path.split("/", 1)[0] for path in report_by_path}
    if "public" not in top_level_entries:
        return []

    lines: List[str] = ["## Project focus", "", "focus from repo structure:"]
    lines.append("    [core-root] public/ - primary shipped web application")

    if "server.js" in report_by_path:
        lines.append(
            "    [core-runtime-bridge] server.js - local dev server and API bridge for the public application"
        )

    for root_name, description in supporting_root_hints:
        if root_name in top_level_entries:
            lines.append(f"    [supporting-root] {root_name}/ - {description}")

    if ".gitignore" in report_by_path:
        lines.append(
            "    [ignored-scope] .gitignore influences which generated, local, or secret files are intentionally excluded"
        )

    for path, fallback in core_public_file_hints:
        report = report_by_path.get(path)
        if not report:
            continue
        summary = summarize_core_file_hint(report, fallback)
        lines.append(f"    [suggested-core-file] {path} - {summary}")

    lines.append("")
    return lines


def format_api_context(file_reports: List[FileReport]) -> List[str]:
    """Render contextual API posture notes inferred from the scanned project."""
    report_by_path = build_report_index(file_reports)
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
        for rel_path, report in _iter_file_reports(cast(List[Any], file_reports))
        if _as_defs_list(report.get("apis"))
    ]
    external_provider_paths = [path for path in provider_paths if not path.startswith("public/")]
    if external_provider_paths:
        lines.append(
            "    [runtime-provider] runtime endpoints currently live in "
            + ", ".join(external_provider_paths)
        )

    methods_by_path = collect_api_methods(file_reports)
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


def format_api_section(
    file_reports: List[FileReport],
    *,
    root: str = "",
    include_mcp: bool = False,
) -> List[str]:
    """Render the full API section including context and detected endpoints."""
    from analysis import api_surface as _api_surface  # noqa: PLC0415

    format_api_surface = _api_surface.format_api_surface
    is_test_rel_path = _report_normalize.is_test_rel_path

    lines: List[str] = ["## API endpoints", ""]
    count = 0
    context_lines = format_api_context(file_reports)
    if context_lines:
        count += 1
        lines += context_lines
        lines.append("")

    if root:
        surface_lines = format_api_surface(file_reports, root, include_mcp=include_mcp)
        if surface_lines:
            count += 1
            lines += surface_lines

    for rel_path, report in _iter_file_reports(cast(List[Any], file_reports)):
        apis = _as_defs_list(report.get("apis"))
        if not apis:
            continue
        rel_posix = rel_path.replace("\\", "/")
        if is_test_rel_path(rel_posix):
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
