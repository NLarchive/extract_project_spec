"""CLI orchestration entrypoint for project extraction."""
# pyright: reportPrivateUsage=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false

from __future__ import annotations

import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, cast

import analysis.feature_exposure as feature_exposure
import reporting.markdown_sections as markdown_sections
from reporting.html_report import render_html_report
import scanner.walker as _walker
import scanner.parser_dispatch as _dispatch
import scanner.registry as _registry
import scanner.report_normalize as _report_normalize
from scanner.report_contracts import FileReport, SectionBundle, as_file_report


# ── CLI entry-point ──────────────────────────────────────────────────────────

def _normalize_report_newlines(text: str) -> str:
    """Normalize embedded source text before applying the requested output ending."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def run_cli(argv: Optional[List[str]] = None) -> None:
    """Parse CLI args, run extraction pipeline, and write requested outputs."""
    ap = argparse.ArgumentParser(
        description="Extract project structure and function specs to Markdown."
    )
    ap.add_argument("--root", default=None, help="Project root directory")
    ap.add_argument("--output", default=None, help="Output Markdown file")
    ap.add_argument("--no-timestamp", action="store_true", help="Omit the generation timestamp for reproducible reports.")
    ap.add_argument("--line-endings", choices=("lf", "crlf"), default="lf", help="Line endings for Markdown and HTML reports (default: lf).")
    ap.add_argument("--no-tree", action="store_true", help="Omit the folder structure section")
    ap.add_argument("--max-files", type=_positive_int, default=None, help="Maximum files per scanned root.")
    ap.add_argument("--max-total-bytes", type=_positive_int, default=None, help="Maximum aggregate file bytes per scanned root.")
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
        help="Text shown in «» for symbols with no docstring (default: 'docstring: none'). Pass '' to suppress.",
    )
    ap.add_argument("--exclude-tests", action="store_true", help="Omit files under a tests/ directory.")
    ap.add_argument("--exclude-data", action="store_true", help="Omit JSON/YAML files under a data/ directory.")
    ap.add_argument(
        "--only-exports",
        action="store_true",
        help="Show only exported symbols. Headings and config keys are always shown.",
    )
    ap.add_argument("--verbose", action="store_true", help="Print per-file definition counts to stderr.")
    ap.add_argument("--no-file-summary", action="store_true", help="Omit per-file summary lines in the file structures section.")
    ap.add_argument("--no-relations", action="store_true", help="Omit the relations structure section.")
    ap.add_argument("--no-flow", action="store_true", help="Omit the flow structure section.")
    ap.add_argument("--no-apis", action="store_true", help="Omit the API endpoints section.")
    ap.add_argument("--feature-exposure", action="store_true", help="Include a Feature exposure section (data formats, schemas, connectors).")
    ap.add_argument("--bridge", default=None, metavar="ROOT2", help="Analyse cross-project bridge with a second project root. Implies --feature-exposure.")
    ap.add_argument("--exposure-json", default=None, metavar="PATH", help="Write the feature-exposure report as JSON (for machine consumption).")
    ap.add_argument("--structure-json", default=None, metavar="PATH", help="Write a graph-display-compatible JSON structure file (nodes + links from relations and flow).")
    ap.add_argument("--output-html", default=None, metavar="PATH", help="Write a self-contained HTML report with folder structure, file details, trust badges, relations, flow, and API sections.")
    ap.add_argument("--graph-json", default=None, metavar="PATH", help="Write a semantic graph JSON with typed nodes, typed edges, evidence, and confidence metadata.")
    ap.add_argument("--openapi", default=None, metavar="PATH", help="Write an OpenAPI 3.1 document generated from the canonical semantic model.")
    ap.add_argument("--fail-on-guarded", action="store_true", help="Exit non-zero when any scanned file is parsed below the confidence threshold of 0.70.")
    ap.add_argument(
        "--list-unsupported",
        action="store_true",
        help="Print file paths that used unsupported extensions and were not parsed.",
    )
    ap.add_argument(
        "--docstring-check",
        action="store_true",
        help=(
            "Annotate each symbol with docstring quality. "
            "Flags missing @param / @returns gaps as «incomplete - ...» in PROJECT_SPEC.md."
        ),
    )
    ap.add_argument(
        "--write-missing-docs",
        "--miss-docs",
        action="store_true",
        help="Write PROJECT_DOCS.md (missing docstring audit) alongside PROJECT_SPEC.md. Default: off. Alias: --miss-docs.",
    )
    ap.add_argument("--include-docs-audit", action="store_true", help="Include a compact docstring audit section directly in PROJECT_SPEC.md.")
    ap.add_argument("--include-parser-trust", action="store_true", help="Include the per-parser trust and coverage section in PROJECT_SPEC.md.")
    ap.add_argument("--include-benchmarks", action="store_true", help="Include the benchmark summary section in PROJECT_SPEC.md.")
    ap.add_argument("--include-tasks", action="store_true", help="Include the project tasks section in PROJECT_SPEC.md.")
    ap.add_argument("--include-mcp", action="store_true", help="Include MCP tool detection and suggestions in the API endpoints section.")
    args = ap.parse_args(argv)

    root = os.path.normpath(os.path.abspath(args.root)) if args.root else _walker.default_project_root()
    output_path = os.path.normpath(os.path.abspath(args.output)) if args.output else os.path.join(root, "PROJECT_SPEC.md")
    project_docs_path = os.path.join(os.path.dirname(output_path), _registry.project_docs_basename())

    # Resolve every path argument against the original working directory so
    # the command can be run from any directory on this machine.
    path_options = {"--root", "--output", "--bridge", "--output-html", "--graph-json",
                    "--openapi", "--structure-json", "--exposure-json"}
    raw_args = list(sys.argv[1:] if argv is None else argv)
    normalized_args: List[str] = []
    expect_path = False
    saw_root = False
    for arg in raw_args:
        if expect_path:
            normalized_args.append(os.path.abspath(arg))
            expect_path = False
        elif arg in path_options:
            normalized_args.append(arg)
            expect_path = True
            saw_root = saw_root or arg == "--root"
        elif any(arg.startswith(option + "=") for option in path_options):
            option, value = arg.split("=", 1)
            saw_root = saw_root or option == "--root"
            normalized_args.append(option + "=" + os.path.abspath(value))
        else:
            normalized_args.append(arg)
    if not saw_root:
        normalized_args[0:0] = ["--root", root]
    script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app.py"))
    command = ["python", script_path, *normalized_args]
    cmd_line = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)

    generated_paths = {output_path, project_docs_path}
    for option in (args.output_html, args.graph_json, args.openapi, args.structure_json, args.exposure_json):
        if option:
            generated_paths.add(os.path.normpath(os.path.abspath(option)))
    generated_paths_norm = {os.path.normcase(path) for path in generated_paths}
    report_newline = "\r\n" if args.line_endings == "crlf" else "\n"

    print(f"Root   : {root}")
    print(f"Output : {output_path}")

    gi = _walker.GitignoreFilter(root, root_only=bool(args.root))
    output_lines: List[str] = []
    folder_lines: List[str] = []

    project_name = os.path.basename(root)
    now = "" if args.no_timestamp else datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    output_lines.append(f"# Project Specification: {project_name}")
    if now:
        output_lines.append(f"Generated: {now}")
    output_lines.append(f"<!-- To update this file, run: {cmd_line} -->")
    output_lines.append("")

    if not args.no_tree:
        output_lines.append("## Folder structure")
        output_lines.append("")
        folder_lines = _walker.build_folder_structure_lines(root, gi, output_path=output_path, exclude_paths=generated_paths,
                                                            max_files=args.max_files, max_total_bytes=args.max_total_bytes)
        output_lines += folder_lines
        output_lines += ["", "---", ""]

    files = _walker.walk_project(root, gi, max_files=args.max_files, max_total_bytes=args.max_total_bytes,
                                 exclude_paths=generated_paths)
    parsed_count = 0
    missing_label = args.missing_doc_label
    file_section_options = markdown_sections.FileSectionOptions(
        missing_label=missing_label,
        include_file_summary=not args.no_file_summary,
    )
    files = [(absolute, relative) for absolute, relative in files
             if os.path.normcase(os.path.normpath(absolute)) not in generated_paths_norm
             and not (args.exclude_tests and (relative.replace("\\", "/").startswith("tests/")
                                              or "/tests/" in relative.replace("\\", "/")))
             and not (args.exclude_data and Path(absolute).suffix.lower() in {".json", ".yml", ".yaml"}
                      and (relative.replace("\\", "/").startswith("data/")
                           or "/data/" in relative.replace("\\", "/")))]
    parsed_reports = _dispatch.parse_file_reports([absolute for absolute, _ in files])
    file_reports: List[FileReport] = []
    file_sections: List[List[str]] = []
    for (abs_path, rel_path), parsed_report in zip(files, parsed_reports):
        if os.path.normcase(os.path.normpath(abs_path)) in generated_paths_norm:
            continue
        rel_posix = rel_path.replace("\\", "/")
        ext = Path(abs_path).suffix.lower()
        if args.exclude_tests and (rel_posix.startswith("tests/") or "/tests/" in rel_posix):
            continue
        if args.exclude_data and ext in (".json", ".yml", ".yaml") and (rel_posix.startswith("data/") or "/data/" in rel_posix):
            continue

        report = dict(parsed_report)
        report["path"] = rel_posix
        if _report_normalize.is_test_rel_path(rel_posix):
            report["flow"] = []
        checker = _registry.docstring_checker_module()
        if getattr(args, "docstring_check", False) and _registry.has_docstring_checker() and checker is not None:
            standards = checker.load_standards(abs_path)
            quality = checker.check_file_report(abs_path, report, standards)
            report = {**report, "quality": quality}
        defs = cast(List[Dict[str, Any]], report.get("defs") or [])

        if args.verbose:
            print(f"  [{len(defs):3d} defs] {rel_posix}", file=sys.stderr)

        if args.only_exports and defs:
            keep_types = {"class", "interface", "trait", "enum"}
            defs = [
                d
                for d in defs
                if d["type"] in keep_types
                or d["type"] == "method"
                or "export" in d.get("signature", "").lower()
                or d["type"] not in ("function", "constant", "method")
            ]
            report = dict(report)
            report["defs"] = defs

        file_reports.append(as_file_report(report))
        section = markdown_sections.format_file_section(
            rel_path,
            report,
            options=file_section_options,
        )
        if section:
            file_sections.append(section)
            parsed_count += 1

    project_focus_lines = markdown_sections.format_project_focus_section(file_reports)
    if project_focus_lines:
        output_lines += project_focus_lines
        output_lines += ["---", ""]

    output_lines.append("## File Structures")
    output_lines.append("")
    for section in file_sections:
        output_lines += section

    parser_trust_lines = markdown_sections.format_parser_trust_section(file_reports) if getattr(args, "include_parser_trust", False) else []
    if parser_trust_lines:
        output_lines += ["---", ""]
        output_lines += parser_trust_lines

    benchmark_lines = markdown_sections.format_benchmarks_section(root) if getattr(args, "include_benchmarks", False) else []
    if benchmark_lines:
        output_lines += ["---", ""]
        output_lines += benchmark_lines

    task_lines = markdown_sections.format_project_tasks_section(root) if getattr(args, "include_tasks", False) else []
    if task_lines:
        output_lines += ["---", ""]
        output_lines += task_lines

    relation_lines: List[str] = []
    if not args.no_relations:
        relation_lines = markdown_sections.format_relations_section(file_reports)
        if relation_lines:
            output_lines += ["---", ""]
            output_lines += relation_lines

    flow_lines: List[str] = []
    if not args.no_flow:
        flow_lines = markdown_sections.format_flow_section(file_reports)
        if flow_lines:
            output_lines += ["---", ""]
            output_lines += flow_lines

    api_lines: List[str] = []
    if not args.no_apis:
        api_lines = markdown_sections.format_api_section(
            file_reports,
            root=root,
            include_mcp=bool(getattr(args, "include_mcp", False)),
        )
        if api_lines:
            output_lines += ["---", ""]
            output_lines += api_lines

    include_docs_audit = bool(getattr(args, "include_docs_audit", False))
    if include_docs_audit:
        docs_audit_lines = markdown_sections.format_docstring_audit_section(
            file_reports,
        )
        if docs_audit_lines:
            output_lines += ["---", ""]
            output_lines += docs_audit_lines

    include_exposure = args.feature_exposure or args.bridge or args.exposure_json
    exposure_report = None
    bridge_result: Dict[str, Any] = {}
    exposure_lines: List[str] = []
    if include_exposure:
        exposure_report = feature_exposure.build_exposure(root, file_reports, project_name)
        exposure_lines = feature_exposure.format_exposure_section(exposure_report)
        if exposure_lines:
            output_lines += ["---", ""]
            output_lines += exposure_lines

    if args.bridge:
        bridge_root = os.path.normpath(os.path.abspath(args.bridge))
        print(f"Bridge : {bridge_root}")
        gi_b = _walker.GitignoreFilter(bridge_root, root_only=True)
        files_b = _walker.walk_project(bridge_root, gi_b, max_files=args.max_files, max_total_bytes=args.max_total_bytes,
                                       exclude_paths=generated_paths)
        files_b = [(absolute, relative) for absolute, relative in files_b
                   if os.path.normcase(os.path.normpath(absolute)) not in generated_paths_norm]
        parsed_bridge_reports = _dispatch.parse_file_reports([absolute for absolute, _ in files_b])
        file_reports_b: List[FileReport] = []
        for (abs_b, rel_b), parsed_report in zip(files_b, parsed_bridge_reports):
            if os.path.normcase(os.path.normpath(abs_b)) in generated_paths_norm:
                continue
            report_b = dict(parsed_report)
            report_b["path"] = rel_b.replace("\\", "/")
            if _report_normalize.is_test_rel_path(report_b["path"]):
                report_b["flow"] = []
            file_reports_b.append(as_file_report(report_b))
        bridge_name = os.path.basename(bridge_root)
        base_exposure = (
            exposure_report
            if isinstance(exposure_report, dict)
            else feature_exposure.build_exposure(root, file_reports, project_name)
        )
        exposure_b = feature_exposure.build_exposure(bridge_root, file_reports_b, bridge_name)
        bridge_result = feature_exposure.analyze_bridge(base_exposure, exposure_b)
        bridge_lines = feature_exposure.format_bridge_section(bridge_result)
        if bridge_lines:
            output_lines += ["---", ""]
            output_lines += bridge_lines

    output_lines += ["---", f"*{parsed_count} files indexed · generated by map_project*"]

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline=report_newline) as fh:
        fh.write(_normalize_report_newlines("\n".join(output_lines)))

    bundle = SectionBundle(
        project_name=project_name,
        generated_at=now,
        root=root,
        folder_lines=folder_lines,
        file_reports=file_reports,
        parser_trust_lines=parser_trust_lines,
        relation_lines=relation_lines,
        flow_lines=flow_lines,
        api_lines=api_lines,
        exposure_lines=exposure_lines,
        task_lines=task_lines,
        benchmark_lines=benchmark_lines,
    )

    if args.output_html:
        output_html_path = os.path.normpath(os.path.abspath(args.output_html))
        html_report = render_html_report(bundle)
        os.makedirs(os.path.dirname(output_html_path), exist_ok=True)
        with open(output_html_path, "w", encoding="utf-8", newline=report_newline) as fh:
            fh.write(_normalize_report_newlines(html_report))
        print(f"HTML report -> {output_html_path}")

    if getattr(args, "write_missing_docs", False):
        audit_label = missing_label or "docstring: none"
        os.makedirs(os.path.dirname(project_docs_path), exist_ok=True)
        with open(project_docs_path, "w", encoding="utf-8", newline=report_newline) as fh:
            fh.write(_normalize_report_newlines("\n".join(markdown_sections.format_missing_docs_section(file_reports, missing_label=audit_label))))
        print(f"Missing docs audit -> {project_docs_path}")

    print(f"Done - {parsed_count} files indexed -> {output_path}")

    if args.list_unsupported:
        unsupported_paths: List[str] = []
        for report in file_reports:
            parser_meta = cast(Dict[str, Any], report.get("parser") or {})
            module_name = str(parser_meta.get("module_name") or "").strip()
            if module_name:
                continue
            rel_path = str(report.get("path") or "").strip()
            if rel_path:
                unsupported_paths.append(rel_path)
        if unsupported_paths:
            print("Unsupported files:")
            for rel_path in sorted(unsupported_paths):
                print(f"  - {rel_path}")
        else:
            print("Unsupported files: none")

    if args.exposure_json and exposure_report:
        ej_path = os.path.normpath(os.path.abspath(args.exposure_json))
        report_out = dict(exposure_report)
        if args.bridge:
            report_out["bridge"] = bridge_result
        os.makedirs(os.path.dirname(ej_path), exist_ok=True)
        with open(ej_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report_out, fh, indent=2, ensure_ascii=False)
        print(f"Exposure JSON -> {ej_path}")

    if args.structure_json:
        from analysis.semantic_graph import build_structure_json as _build_structure_json  # noqa: PLC0415

        structure_path = os.path.normpath(os.path.abspath(args.structure_json))
        structure = _build_structure_json(file_reports, project_name=project_name)
        os.makedirs(os.path.dirname(structure_path), exist_ok=True)
        with open(structure_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(structure, fh, indent=2, ensure_ascii=False)
        print(f"Structure JSON -> {structure_path}")

    semantic_graph = None
    if getattr(args, "graph_json", None) or getattr(args, "openapi", None):
        from analysis.semantic_graph import build_semantic_graph as _build_sg  # noqa: PLC0415

        semantic_graph = _build_sg(file_reports, root=root)

    if getattr(args, "graph_json", None) and semantic_graph:
        from analysis.semantic_graph import export_graph_json as _export_gj  # noqa: PLC0415

        graph_path = os.path.normpath(os.path.abspath(args.graph_json))
        graph_dir = os.path.dirname(graph_path)
        if graph_dir:
            os.makedirs(graph_dir, exist_ok=True)
        with open(graph_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(_export_gj(semantic_graph, project_name=project_name), fh, indent=2, ensure_ascii=False)
        print(f"Semantic graph JSON -> {graph_path}")

    if getattr(args, "openapi", None) and semantic_graph:
        from analysis.semantic_graph import build_openapi_31 as _build_oa  # noqa: PLC0415

        openapi_path = os.path.normpath(os.path.abspath(args.openapi))
        openapi_dir = os.path.dirname(openapi_path)
        if openapi_dir:
            os.makedirs(openapi_dir, exist_ok=True)
        with open(openapi_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(_build_oa(semantic_graph, project_name=project_name), fh, indent=2, ensure_ascii=False)
        print(f"OpenAPI 3.1 -> {openapi_path}")

    if args.fail_on_guarded:
        flagged = []
        threshold = _registry.fail_on_guarded_threshold()
        for report in file_reports:
            rel_path = str(report.get("path") or "")
            parser_meta = report.get("parser") or {}
            confidence = parser_meta.get("confidence")
            if isinstance(confidence, (int, float)) and confidence < threshold:
                flagged.append(
                    f"{rel_path} ({parser_meta.get('module_name', 'unknown')} confidence {confidence:.2f})"
                )
        if flagged:
            print("Failing because low-confidence parser results were detected:", file=sys.stderr)
            for item in flagged:
                print(f"  - {item}", file=sys.stderr)
            raise SystemExit(2)
