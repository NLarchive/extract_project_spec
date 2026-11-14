"""test_contracts.py
===================
Contract tests using Pydantic v2 models.

Each model precisely defines what ``parse_file_report()`` must always return.
A schema mismatch raises a ``ValidationError`` immediately, catching silent
structural changes before they affect downstream consumers.

Test groups
-----------
TestReportSchema       Validates that parse_file_report output conforms to the
                       FileReport model for a variety of real and synthetic files.
TestSectionSchemas     Validates that _format_relations_section,
                       _format_flow_section, and _format_api_section return well-formed list[str].
"""

from __future__ import annotations

import os
from typing import Any, List, Literal

import pytest
from pydantic import BaseModel, ValidationError, field_validator

import app
import map_project as eps
import reporting.markdown_sections as markdown_sections
from scanner.report_contracts import SectionBundle
import scanner.walker as walker

# ── Pydantic contracts ────────────────────────────────────────────────────────

# Valid stage names that _infer_flow may produce
_VALID_STAGES = {"input", "transform", "state", "output"}

# Valid relation kinds that _extract_relations may produce
_VALID_RELATION_KINDS = {"import", "import-from", "export-from", "require", "asset"}


class DefEntry(BaseModel):
    """Schema contract for one parsed definition entry."""

    name: str
    type: str
    parent: str
    signature: str
    docstring: str
    line: int

    @field_validator("line")
    @classmethod
    def line_non_negative(cls, v: int) -> int:
        """Validate that parsed line numbers are never negative.

        @param v: Candidate line number from a parsed definition entry.
        @returns: The validated non-negative line number.
        """
        assert v >= 0, "line must be >= 0"
        return v


class RelationEntry(BaseModel):
    """Schema contract for one extracted relation entry."""

    kind: str
    target: str

    @field_validator("kind")
    @classmethod
    def kind_is_known(cls, v: str) -> str:
        """Validate that a relation kind is part of the supported set.

        @param v: Candidate relation kind value.
        @returns: The validated relation kind.
        """
        assert v in _VALID_RELATION_KINDS, f"Unknown relation kind: {v!r}"
        return v

    @field_validator("target")
    @classmethod
    def target_non_empty(cls, v: str) -> str:
        """Validate that a relation target string is not blank.

        @param v: Candidate relation target value.
        @returns: The validated non-blank relation target.
        """
        assert v.strip(), "relation target must not be blank"
        return v


class FlowItem(BaseModel):
    """Schema contract for one inferred flow-stage entry."""

    stage: str
    signals: List[str]

    @field_validator("stage")
    @classmethod
    def stage_is_valid(cls, v: str) -> str:
        """Validate that a flow stage name is one of the supported values.

        @param v: Candidate flow stage string.
        @returns: The validated flow stage string.
        """
        assert v in _VALID_STAGES, f"Unknown flow stage: {v!r}"
        return v

    @field_validator("signals")
    @classmethod
    def signals_non_empty(cls, v: List[str]) -> List[str]:
        """Validate that a flow item contains at least one signal name.

        @param v: Candidate signal list for a flow stage.
        @returns: The validated signal list.
        """
        assert len(v) >= 1, "flow item must have at least one signal"
        return v


class ApiEntry(BaseModel):
    """Schema contract for one detected API route entry."""

    kind: Literal["route"]
    method: str
    path: str

    @field_validator("method")
    @classmethod
    def method_non_empty(cls, v: str) -> str:
        """Validate that an API method string is present.

        @param v: Candidate HTTP method string.
        @returns: The validated non-blank method string.
        """
        assert v.strip(), "api method must not be blank"
        return v

    @field_validator("path")
    @classmethod
    def path_is_http_path(cls, v: str) -> str:
        """Validate that an API path looks like an HTTP route.

        @param v: Candidate API path string.
        @returns: The validated HTTP-style path string.
        """
        assert v.startswith("/"), f"api path must start with '/': {v!r}"
        return v


class CallEntry(BaseModel):
    """Schema contract for one call-site entry emitted by a parser."""

    callee: str
    inside: str
    line: int
    evidence: str


class FileReport(BaseModel):
    """Schema contract for the full parse_file_report output payload."""

    defs: List[DefEntry]
    file_summary: str
    relations: List[RelationEntry]
    flow: List[FlowItem]
    apis: List[ApiEntry]
    calls: List[Any] = []


class TestSectionBundleContract:
    """SectionBundle should carry the canonical renderer payload shape."""

    def test_section_bundle_accepts_required_fields(self) -> None:
        """Verify SectionBundle stores mandatory fields for renderers."""
        bundle = SectionBundle(
            project_name="map_project",
            generated_at="2026-05-15 17:33",
            root="/repo",
            folder_lines=["src", "src/app.py"],
            file_reports=[
                {
                    "path": "app.py",
                    "defs": [],
                    "file_summary": "",
                    "relations": [],
                    "flow": [],
                    "apis": [],
                    "calls": [],
                    "parser": {},
                    "diagnostics": [],
                    "completeness": {"status": "not-applicable", "criteria": [], "notes": []},
                }
            ],
            parser_trust_lines=["## Parser trust"],
            relation_lines=["## Relations structure"],
            flow_lines=["## Flow structure"],
            api_lines=["## API endpoints"],
        )
        assert bundle.project_name == "map_project"
        assert bundle.file_reports[0]["path"] == "app.py"
        assert bundle.exposure_lines is None


# ── Helpers ───────────────────────────────────────────────────────────────────


def _validate_report(abs_path: str) -> FileReport:
    """Parse a file and validate the result against the FileReport schema.

    @param abs_path: Absolute path to the file that should be parsed.
    @returns: Validated FileReport model for the parsed file.
    """
    raw = eps.parse_file_report(abs_path)
    return FileReport.model_validate(raw)


# ── TestReportSchema ──────────────────────────────────────────────────────────


class TestReportSchema:
    """parse_file_report() output must always conform to FileReport."""

    def test_js_file_with_jsdoc_and_import(self, make_js_file):
        """Verify a small JSDoc module validates and preserves import metadata.

        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        path = make_js_file(
            "module",
            """/**\n * Module summary.\n */\nimport './dep.js';\nexport function load() {}\n""",
        )
        report = _validate_report(path)
        assert report.file_summary == "Module summary."
        assert any(r.kind == "import" and r.target == "./dep.js" for r in report.relations)
        assert any(f.stage == "input" for f in report.flow)

    def test_py_file_with_docstring_and_imports(self, make_py_file):
        """Verify a small Python module validates and preserves imports and flow.

        @param make_py_file: Fixture that writes a temporary Python file.
        """
        path = make_py_file(
            "service",
            '"""Load and save records.\"\"\"\nimport os\nimport json\n\ndef load_data(): pass\ndef save_data(): pass\n',
        )
        report = _validate_report(path)
        assert "load" in report.file_summary.lower() or "save" in report.file_summary.lower()
        import_targets = {r.target for r in report.relations}
        assert "os" in import_targets
        assert "json" in import_targets
        stages = {f.stage for f in report.flow}
        assert "input" in stages
        assert "state" in stages

    def test_js_file_with_no_content_returns_empty_report(self, make_js_file):
        """Verify an empty JavaScript file yields an empty validated report.

        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        path = make_js_file("empty", "")
        report = _validate_report(path)
        assert report == FileReport(defs=[], file_summary="", relations=[], flow=[], apis=[])

    def test_real_server_js_conforms_to_schema(self, repo_root):
        """Verify the real server.js file conforms to the FileReport contract.

        @param repo_root: Absolute path to the main repository root fixture.
        """
        server_js = os.path.join(repo_root, "server.js")
        assert os.path.isfile(server_js), "server.js must exist for this test"
        report = _validate_report(server_js)
        # All require() calls must have non-empty targets
        for rel in report.relations:
            assert rel.target.strip(), f"Blank relation target in server.js: {rel}"

    def test_real_app_py_conforms_to_schema(self, extractor_root):
        """Verify the extractor app.py file conforms to the FileReport contract.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        app_py = os.path.join(extractor_root, "app.py")
        report = _validate_report(app_py)
        def_names = {d.name for d in report.defs}
        assert "parse_file_report" in def_names
        assert "GitignoreFilter" in def_names

    def test_unknown_extension_returns_empty_report(self, tmp_path):
        """Verify unknown file extensions still validate as empty reports.

        @param tmp_path: pytest temporary directory fixture.
        """
        path = str(tmp_path / "binary.xyz")
        with open(path, "wb") as fh:
            fh.write(b"\x00\x01\x02")
        raw = app.parse_file_report(path)
        report = FileReport.model_validate(raw)
        assert report.defs == []
        assert report.relations == []
        assert report.flow == []


# ── TestSectionSchemas ────────────────────────────────────────────────────────


class TestSectionSchemas:
    """Section formatters must return list[str]."""

    def _build_file_reports(self, extractor_root):
        """Build parsed file reports for the extractor project fixture.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from scanner.report_contracts import as_file_report as _afr
        gi = walker.GitignoreFilter(extractor_root, root_only=True)
        files = walker.walk_project(extractor_root, gi)
        reports = []
        for abs_, rel in files:
            report = dict(eps.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            reports.append(_afr(report))
        return reports

    def test_relations_section_is_list_of_strings(self, extractor_root):
        """Verify the relations formatter returns a list of strings.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_relations_section(file_reports)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)

    def test_relations_section_starts_with_header(self, extractor_root):
        """Verify the relations section begins with its Markdown header.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_relations_section(file_reports)
        assert lines[0] == "## Relations structure"

    def test_flow_section_is_list_of_strings(self, extractor_root):
        """Verify the flow formatter returns a list of strings.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_flow_section(file_reports)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)

    def test_flow_section_starts_with_header(self, extractor_root):
        """Verify the flow section begins with its Markdown header.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_flow_section(file_reports)
        assert lines[0] == "## Flow structure"

    def test_api_section_is_list_of_strings(self, extractor_root):
        """Verify the API formatter returns a list of strings.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_api_section(file_reports)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)

    def test_api_section_starts_with_header(self, extractor_root):
        """Verify the API section begins with its Markdown header.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = [
            (
                "server.js",
                {
                    "apis": [
                        {"kind": "route", "method": "GET", "path": "/api/health"},
                    ]
                },
            )
        ]
        lines = markdown_sections.format_api_section(file_reports)
        assert lines[0] == "## API endpoints"

    def test_parser_trust_section_is_list_of_strings(self, extractor_root):
        """Verify the parser trust formatter returns a list of strings."""
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_parser_trust_section(file_reports)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)

    def test_parser_trust_section_contains_aggregate_table_header(self, extractor_root):
        """Verify parser trust output includes the project-wide aggregate table."""
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_parser_trust_section(file_reports)
        text = "\n".join(lines)
        assert "| parser | mode | trust | avg confidence | files |" in text

    def test_parser_trust_section_excludes_unsupported_from_aggregate_rows(self):
        """Verify unsupported files are counted separately, not rendered as an unknown parser row."""
        file_reports = [
            ("README.txt", {"defs": [], "relations": [], "flow": [], "apis": []}),
            (
                "module.py",
                {
                    "defs": [],
                    "relations": [],
                    "flow": [],
                    "apis": [],
                    "parser": {
                        "module_name": "python_parser",
                        "parser_mode": "ast",
                        "trust_level": "high",
                        "confidence": 0.97,
                    },
                },
            ),
        ]
        lines = markdown_sections.format_parser_trust_section(file_reports)
        joined = "\n".join(lines)
        assert "| unknown |" not in joined
        assert "[unsupported] 1 files used unsupported extensions" in joined

    def test_flow_lines_contain_only_valid_stages(self, extractor_root):
        """Verify every rendered flow tag uses a stage from the valid set.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        file_reports = self._build_file_reports(extractor_root)
        lines = markdown_sections.format_flow_section(file_reports)
        import re
        tag_re = re.compile(r"^\s+\[(\w+)\]")
        for line in lines:
            m = tag_re.match(line)
            if m:
                assert m.group(1) in _VALID_STAGES, f"Unknown stage tag in output: {line!r}"


# ── TestStructureJsonSchema ───────────────────────────────────────────────────


class TestStructureJsonSchema:
    """build_structure_json must conform to the career-graph schema."""

    def _build_structure(self, extractor_root):
        """Build structure JSON for the extractor project fixture.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        gi = walker.GitignoreFilter(extractor_root, root_only=True)
        files = walker.walk_project(extractor_root, gi)
        reports = [(rel.replace("\\", "/"), eps.parse_file_report(abs_)) for abs_, rel in files]
        return eps.build_structure_json(reports, project_name="test")

    def test_all_nodes_have_required_keys(self, extractor_root):
        """Verify every generated graph node contains the required schema keys.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        data = self._build_structure(extractor_root)
        for node in data["rawNodes"]:
            assert "id" in node
            assert "labels" in node and isinstance(node["labels"], list)
            assert "properties" in node and isinstance(node["properties"], dict)
            assert "name" in node["properties"]
            assert "layer" in node["properties"]

    def test_all_relationships_have_required_keys(self, extractor_root):
        """Verify every generated graph relationship contains the required keys.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        data = self._build_structure(extractor_root)
        for rel in data["rawRelationships"]:
            assert "source" in rel
            assert "target" in rel
            assert "type" in rel

    def test_node_ids_unique(self, extractor_root):
        """Verify generated graph node identifiers are unique.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        data = self._build_structure(extractor_root)
        ids = [n["id"] for n in data["rawNodes"]]
        assert len(ids) == len(set(ids)), "Duplicate node ids found"

    def test_relationship_endpoints_reference_existing_nodes(self, extractor_root):
        """Verify every relationship endpoint points at an existing node id.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        data = self._build_structure(extractor_root)
        node_ids = {n["id"] for n in data["rawNodes"]}
        for rel in data["rawRelationships"]:
            assert rel["source"] in node_ids, f"source {rel['source']} not in nodes"
            assert rel["target"] in node_ids, f"target {rel['target']} not in nodes"


# ── TestApiParser ─────────────────────────────────────────────────────────────


class TestApiParser:
    """Contract tests for the api_parser module."""

    def _build_file_reports(self, root):
        """Build parsed file reports for a project root used by API parser tests.

        @param root: Absolute project root to scan.
        """
        from scanner.report_contracts import as_file_report as _afr
        gi = walker.GitignoreFilter(root, root_only=True)
        files = walker.walk_project(root, gi)
        reports = []
        for abs_, rel in files:
            report = dict(app.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            reports.append(_afr(report))
        return reports

    def test_detect_mcp_tools_returns_list(self, extractor_root):
        """Verify detect_mcp_tools returns an empty list for the extractor project.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        result = api_parser.detect_mcp_tools(extractor_root, file_reports)
        assert isinstance(result, list)
        # Extractor has no MCP tools
        assert len(result) == 0

    def test_detect_cli_entries_finds_no_tests(self, extractor_root):
        """Verify detected CLI entries never point at test files.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        result = api_parser.detect_cli_entries(extractor_root, file_reports)
        assert isinstance(result, list)
        # Test files with __main__ should be excluded
        for entry in result:
            assert "test" not in entry["file"].lower()

    def test_identify_core_surface_excludes_tests(self, extractor_root):
        """Verify core-surface candidates exclude files from test directories.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        candidates = api_parser.identify_core_surface(file_reports)
        assert isinstance(candidates, list)
        for c in candidates:
            assert "test" not in c["file"].lower(), f"Test file in candidates: {c['file']}"

    def test_identify_core_surface_excludes_minified(self):
        """Verify minified vendor files are excluded from core-surface candidates."""
        import analysis.api_surface as api_parser

        file_reports = [
            {"path": "lib/d3.v7.min.js", "defs": [{"name": "T", "type": "function"}] * 10, "flow": [], "apis": [], "relations": []},
            {"path": "src/app.js", "defs": [{"name": "main", "type": "function"}] * 5, "flow": [{"stage": "input"}], "apis": [], "relations": []},
        ]
        candidates = api_parser.identify_core_surface(file_reports)
        files = [c["file"] for c in candidates]
        assert "lib/d3.v7.min.js" not in files
        assert "src/app.js" in files

    def test_identify_core_surface_excludes_internal_parser_helpers(self):
        """Verify parser-side JS helper scripts are excluded from API/MCP candidates."""
        import analysis.api_surface as api_parser

        file_reports = [
            {"path": "parsers/js_ast_helper.mjs", "defs": [{"name": "clean", "type": "function"}] * 8, "flow": [], "apis": [], "relations": []},
            {"path": "app.py", "defs": [{"name": "parse_file_report", "type": "function"}] * 5, "flow": [{"stage": "transform"}], "apis": [], "relations": []},
        ]
        candidates = api_parser.identify_core_surface(file_reports)
        files = [c["file"] for c in candidates]
        assert "parsers/js_ast_helper.mjs" not in files
        assert "app.py" in files

    def test_identify_core_surface_excludes_benchmark_files(self):
        """Verify benchmark harness files are excluded from API/MCP candidates."""
        import analysis.api_surface as api_parser

        file_reports = [
            {"path": "benchmarks/run.py", "defs": [{"name": "main", "type": "function"}] * 8, "flow": [{"stage": "transform"}], "apis": [], "relations": []},
            {"path": "analysis/semantic_graph.py", "defs": [{"name": "build_semantic_graph", "type": "function"}] * 5, "flow": [{"stage": "transform"}], "apis": [], "relations": []},
        ]
        candidates = api_parser.identify_core_surface(file_reports)
        files = [c["file"] for c in candidates]
        assert "benchmarks/run.py" not in files
        assert "analysis/semantic_graph.py" in files

    def test_format_api_surface_returns_list_of_strings(self, extractor_root):
        """Verify format_api_surface returns Markdown-ready string lines.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        lines = api_parser.format_api_surface(file_reports, extractor_root)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)

    def test_format_api_surface_no_longer_reports_missing_http_surface(self, extractor_root):
        """Verify the extractor project no longer reports a missing HTTP surface.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        lines = api_parser.format_api_surface(file_reports, extractor_root)
        joined = "\n".join(lines)
        assert "[no-http-routes]" not in joined
        assert "[no-mcp-tools]" not in joined

    def test_format_api_surface_includes_candidates(self, extractor_root):
        """Verify the formatted API surface includes candidate entries.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        lines = api_parser.format_api_surface(file_reports, extractor_root)
        joined = "\n".join(lines)
        assert "[candidate]" in joined

    def test_format_api_surface_includes_suggestions(self, extractor_root):
        """Verify the formatted API surface includes automation suggestions when MCP is enabled.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        lines = api_parser.format_api_surface(file_reports, extractor_root, include_mcp=True)
        joined = "\n".join(lines)
        assert "[suggest-mcp]" in joined
        assert "[suggest-http]" not in joined

    def test_format_api_surface_excludes_mcp_by_default(self, extractor_root):
        """Verify the formatted API surface excludes MCP hints when include_mcp is off.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.api_surface as api_parser

        file_reports = self._build_file_reports(extractor_root)
        lines = api_parser.format_api_surface(file_reports, extractor_root)
        joined = "\n".join(lines)
        assert "[suggest-mcp]" not in joined
        assert "[mcp-tool]" not in joined

    def test_main_repo_cli_entries_detected(self, repo_root):
        """Verify CLI entry points are detected in the main repository.

        @param repo_root: Absolute path to the main repository root fixture.
        """
        import analysis.api_surface as api_parser

        gi = walker.GitignoreFilter(repo_root, root_only=False)
        files = walker.walk_project(repo_root, gi)
        file_reports = [(rel, app.parse_file_report(abs_)) for abs_, rel in files]
        cli = api_parser.detect_cli_entries(repo_root, file_reports)
        cli_files = [e["file"] for e in cli]
        # Main project has tool scripts with process.argv
        assert any("tools/scripts/" in f for f in cli_files)

    def test_main_repo_core_surface_includes_task_database(self, repo_root):
        """Verify the main repo exposes task-database code as a core-surface candidate.

        @param repo_root: Absolute path to the main repository root fixture.
        """
        import analysis.api_surface as api_parser

        gi = walker.GitignoreFilter(repo_root, root_only=False)
        files = walker.walk_project(repo_root, gi)
        file_reports = [(rel, app.parse_file_report(abs_)) for abs_, rel in files]
        candidates = api_parser.identify_core_surface(file_reports)
        files = [c["file"] for c in candidates]
        assert any("task-database" in f for f in files)


# ── TestFeatureExposure ───────────────────────────────────────────────────────


class TestFeatureExposure:
    """Contract tests for feature_exposure module."""

    def _build_file_reports(self, root):
        """Build parsed file reports for a project root used by exposure tests.

        @param root: Absolute project root to scan.
        """
        from scanner.report_contracts import as_file_report as _afr
        gi = walker.GitignoreFilter(root, root_only=True)
        files = walker.walk_project(root, gi)
        reports = []
        for abs_, rel in files:
            report = dict(app.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            reports.append(_afr(report))
        return reports

    # -- detect_data_formats --

    def test_detect_data_formats_returns_produce_consume(self, extractor_root):
        """Verify detect_data_formats returns produce and consume maps.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.feature_exposure as feature_exposure

        file_reports = self._build_file_reports(extractor_root)
        result = feature_exposure.detect_data_formats(extractor_root, file_reports)
        assert "produce" in result
        assert "consume" in result
        assert isinstance(result["produce"], dict)
        assert isinstance(result["consume"], dict)

    def test_detect_data_formats_from_synthetic_json_write(self, tmp_dir, make_js_file):
        """Verify JSON write patterns are classified as produced formats.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("writer", "JSON.stringify(data);\nfs.writeFileSync('out.json', json);")
        file_reports = [{"path": "writer.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_data_formats(tmp_dir, file_reports)
        assert "json" in result["produce"]

    def test_detect_data_formats_from_synthetic_csv_read(self, tmp_dir, make_js_file):
        """Verify CSV read patterns are classified as consumed formats.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("reader", "const rows = parseCsvLine(raw);")
        file_reports = [{"path": "reader.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_data_formats(tmp_dir, file_reports)
        assert "csv" in result["consume"]

    def test_detect_data_formats_excludes_test_files(self, tmp_dir, make_js_file):
        """Verify data-format detection ignores files recognized as tests.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("thing.test", "JSON.stringify(data);")
        file_reports = [{"path": "tests/thing.test.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_data_formats(tmp_dir, file_reports)
        assert not result.get("produce", {}).get("json")

    # -- detect_schemas --

    def test_detect_schemas_finds_schema_and_template_files(self):
        """Verify detect_schemas tags schema and template file paths correctly."""
        import analysis.feature_exposure as feature_exposure

        file_reports = [
            {"path": "tasksDB/_schema/graph.schema.json"},
            {"path": "tasksDB/_templates/starter.json"},
            {"path": "src/app.js"},
        ]
        result = feature_exposure.detect_schemas(file_reports)
        kinds = [r["kind"] for r in result]
        assert "schema" in kinds
        assert "data-template" in kinds

    # -- detect_connectors --

    def test_detect_connectors_finds_class(self, tmp_dir, make_js_file):
        """Verify connector classes are detected from JavaScript source text.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("my-adapter", "class FooConnector extends BaseConnector { }")
        file_reports = [{"path": "my-adapter.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_connectors(tmp_dir, file_reports)
        assert any(c["kind"] == "connector" and c["name"] == "FooConnector" for c in result)

    def test_detect_connectors_finds_mapping_function(self, tmp_dir, make_js_file):
        """Verify mapping functions are detected from JavaScript source text.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("mapper", "function mapTaskToAppointment(task) { return {}; }")
        file_reports = [{"path": "mapper.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_connectors(tmp_dir, file_reports)
        assert any(c["kind"] == "mapping" and c["name"] == "mapTaskToAppointment" for c in result)

    def test_detect_connectors_deduplicates(self, tmp_dir, make_js_file):
        """Verify repeated mapping references collapse to one connector result.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("dup", "function mapAToB(x) {}\nconst y = mapAToB(z);\nmapAToB(w);")
        file_reports = [{"path": "dup.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_connectors(tmp_dir, file_reports)
        mapping_names = [c["name"] for c in result if c["kind"] == "mapping"]
        assert mapping_names.count("mapAToB") == 1

    def test_detect_connectors_excludes_normalize_variable(self, tmp_dir, make_js_file):
        """Verify variable names alone do not trigger false connector matches.

        @param tmp_dir: String path to a temporary directory fixture.
        @param make_js_file: Fixture that writes a temporary JavaScript file.
        """
        import analysis.feature_exposure as feature_exposure

        make_js_file("norm", "const normalized = path.toLowerCase();\nconst normalizedPath = foo;")
        file_reports = [{"path": "norm.js", "defs": [], "relations": [], "flow": [], "apis": []}]
        result = feature_exposure.detect_connectors(tmp_dir, file_reports)
        assert len(result) == 0, f"Should not match variable assignments: {result}"

    # -- detect_http_apis --

    def test_detect_http_apis_collects_from_report(self):
        """Verify detect_http_apis forwards route entries already present in reports."""
        import analysis.feature_exposure as feature_exposure

        file_reports = [
            {"path": "server.js", "defs": [], "relations": [], "flow": [],
             "apis": [{"kind": "route", "method": "GET", "path": "/api/health"}]},
        ]
        result = feature_exposure.detect_http_apis(file_reports)
        assert len(result) == 1
        assert result[0]["method"] == "GET"
        assert result[0]["path"] == "/api/health"

    # -- build_exposure --

    def test_build_exposure_has_required_keys(self, extractor_root):
        """Verify build_exposure returns the expected top-level keys.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        import analysis.feature_exposure as feature_exposure

        file_reports = self._build_file_reports(extractor_root)
        exposure = feature_exposure.build_exposure(extractor_root, file_reports)
        assert "project" in exposure
        assert "formats" in exposure
        assert "schemas" in exposure
        assert "connectors" in exposure
        assert "http_apis" in exposure

    # -- analyze_bridge --

    def test_analyze_bridge_detects_shared_json(self):
        """Verify analyze_bridge marks mutually compatible JSON flows as bridge-ready."""
        import analysis.feature_exposure as feature_exposure

        a = {"project": "alpha", "formats": {"produce": {"json": ["a.js"]}, "consume": {"json": ["a.js"]}},
             "connectors": [], "schemas": [], "http_apis": []}
        b = {"project": "beta", "formats": {"produce": {"json": ["b.js"]}, "consume": {"json": ["b.js"]}},
             "connectors": [], "schemas": [], "http_apis": []}
        bridge = feature_exposure.analyze_bridge(a, b)
        assert any(r["format"] == "json" for r in bridge["bridge_ready"])

    def test_analyze_bridge_detects_missing_direction(self):
        """Verify analyze_bridge reports formats that lack a compatible direction."""
        import analysis.feature_exposure as feature_exposure

        a = {"project": "alpha", "formats": {"produce": {"ics": ["a.js"]}, "consume": {}},
             "connectors": [], "schemas": [], "http_apis": []}
        b = {"project": "beta", "formats": {"produce": {}, "consume": {}},
             "connectors": [], "schemas": [], "http_apis": []}
        bridge = feature_exposure.analyze_bridge(a, b)
        assert any(r["format"] == "ics" for r in bridge["bridge_missing"])

    def test_analyze_bridge_recognizes_connector_by_name(self):
        """Verify connector-name matching suppresses unnecessary reverse mapping gaps."""
        import analysis.feature_exposure as feature_exposure

        a = {"project": "web-github-task-manager", "formats": {"produce": {}, "consume": {}},
             "connectors": [], "schemas": [], "http_apis": []}
        b = {"project": "web-appoinment", "formats": {"produce": {}, "consume": {}},
             "connectors": [{"kind": "connector", "file": "conn.js", "name": "GitHubTaskManagerConnector"}],
             "schemas": [], "http_apis": []}
        bridge = feature_exposure.analyze_bridge(a, b)
        needed_froms = [m["from"] for m in bridge["needed_mappings"]]
        # b has a connector targeting a, so only a→b should be needed
        assert "web-github-task-manager" in needed_froms
        assert "web-appoinment" not in needed_froms

    # -- format_exposure_section --

    def test_format_exposure_section_returns_list(self):
        """Verify format_exposure_section returns Markdown-ready string lines."""
        import analysis.feature_exposure as feature_exposure

        exposure = {"project": "test", "formats": {"produce": {"json": ["a.js"]}, "consume": {}},
                    "schemas": [], "connectors": [], "http_apis": []}
        lines = feature_exposure.format_exposure_section(exposure)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)
        assert lines[0] == "## Feature exposure"

    # -- format_bridge_section --

    def test_format_bridge_section_returns_list(self):
        """Verify format_bridge_section returns Markdown-ready string lines."""
        import analysis.feature_exposure as feature_exposure

        bridge = {"projects": ["A", "B"], "bridge_ready": [], "bridge_missing": [],
                  "existing_mappings": [], "needed_mappings": []}
        lines = feature_exposure.format_bridge_section(bridge)
        assert isinstance(lines, list)
        assert "## Bridge analysis: A ↔ B" in lines[0]

    # -- main repo integration --

    def test_main_repo_exposure_has_json_format(self, repo_root):
        """Verify the main repository exposure report includes JSON output support.

        @param repo_root: Absolute path to the main repository root fixture.
        """
        import analysis.feature_exposure as feature_exposure

        gi = walker.GitignoreFilter(repo_root, root_only=False)
        files = walker.walk_project(repo_root, gi)
        file_reports = [(rel, app.parse_file_report(abs_)) for abs_, rel in files]
        exposure = feature_exposure.build_exposure(repo_root, file_reports)
        assert "json" in exposure["formats"]["produce"]

    def test_main_repo_exposure_has_http_endpoints(self, repo_root):
        """Verify the main repository exposure report includes HTTP API entries.

        @param repo_root: Absolute path to the main repository root fixture.
        """
        import analysis.feature_exposure as feature_exposure

        gi = walker.GitignoreFilter(repo_root, root_only=False)
        files = walker.walk_project(repo_root, gi)
        file_reports = [(rel, app.parse_file_report(abs_)) for abs_, rel in files]
        exposure = feature_exposure.build_exposure(repo_root, file_reports)
        assert len(exposure["http_apis"]) > 0
        assert any("/api/tasks" in api["path"] for api in exposure["http_apis"])


# ── TestSemanticGraph ─────────────────────────────────────────────────────────


class TestSemanticGraph:
    """Canonical semantic graph must produce valid typed nodes and edges."""

    def _build_graph(self, extractor_root):
        """Build a semantic graph for the extractor project fixture.

        @param extractor_root: Absolute path to the extractor project root fixture.
        @returns: Pre-built SemanticGraph for the extractor project.
        """
        from analysis.semantic_graph import build_semantic_graph
        from scanner.report_contracts import as_file_report as _afr

        gi = walker.GitignoreFilter(extractor_root, root_only=True)
        files = walker.walk_project(extractor_root, gi)
        file_reports = []
        for abs_, rel in files:
            report = dict(eps.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            file_reports.append(_afr(report))
        return build_semantic_graph(file_reports, root=extractor_root)

    def test_graph_has_file_nodes(self, extractor_root):
        """Verify the semantic graph contains at least one file node.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from analysis.semantic_graph import NodeKind

        graph = self._build_graph(extractor_root)
        file_nodes = [n for n in graph.get_nodes() if n.kind == NodeKind.FILE]
        assert len(file_nodes) > 0

    def test_all_nodes_have_required_fields(self, extractor_root):
        """Verify every node in the graph has id, kind, name, and file.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        graph = self._build_graph(extractor_root)
        for node in graph.get_nodes():
            assert node.id, f"Node missing id: {node}"
            assert node.kind, f"Node missing kind: {node}"
            assert node.name, f"Node missing name: {node}"
            assert node.file is not None, f"Node missing file: {node}"

    def test_all_edges_reference_existing_nodes(self, extractor_root):
        """Verify every edge source and target resolve to known nodes.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        graph = self._build_graph(extractor_root)
        node_ids = {n.id for n in graph.get_nodes()}
        for edge in graph.get_edges():
            assert edge.source_id in node_ids, f"Edge source not in nodes: {edge.source_id}"
            assert edge.target_id in node_ids, f"Edge target not in nodes: {edge.target_id}"

    def test_node_ids_are_unique(self, extractor_root):
        """Verify all node IDs in the graph are unique.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        graph = self._build_graph(extractor_root)
        ids = [n.id for n in graph.get_nodes()]
        assert len(ids) == len(set(ids)), "Duplicate node IDs in semantic graph"

    def test_defines_edges_exist(self, extractor_root):
        """Verify at least one DEFINES edge is created for Python functions.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from analysis.semantic_graph import EdgeKind

        graph = self._build_graph(extractor_root)
        defines_edges = [e for e in graph.get_edges() if e.kind == EdgeKind.DEFINES]
        assert len(defines_edges) > 0

    def test_python_functions_have_high_confidence(self, extractor_root):
        """Verify Python function nodes carry high confidence scores.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from analysis.semantic_graph import NodeKind

        graph = self._build_graph(extractor_root)
        fn_nodes = [n for n in graph.get_nodes() if n.kind == NodeKind.FUNCTION and n.file.endswith(".py")]
        assert all(
            n.confidence >= 0.5
            for n in fn_nodes
        ), "Some Python function nodes have unexpectedly low confidence"


# ── TestCallGraph ─────────────────────────────────────────────────────────────


class TestCallGraph:
    """Call-site extraction must produce valid call entries."""

    def test_python_parser_emits_calls(self, make_py_file):
        """Verify parse_report emits call entries for calls inside functions.

        @param make_py_file: Fixture that writes a temporary Python file.
        """
        from parsers.python_parser import parse_report

        path = make_py_file(
            "caller",
            "def outer():\n    helper()\n    other.method()\n",
        )
        report = parse_report(path)
        assert isinstance(report["calls"], list)
        callees = [c["callee"] for c in report["calls"]]
        assert "helper" in callees

    def test_calls_contain_enclosing_function(self, make_py_file):
        """Verify each call entry records the name of the enclosing function.

        @param make_py_file: Fixture that writes a temporary Python file.
        """
        from parsers.python_parser import parse_report

        path = make_py_file(
            "nested",
            "def process():\n    transform(data)\n",
        )
        report = parse_report(path)
        for call in report["calls"]:
            assert "inside" in call
            assert call["inside"] == "process"

    def test_calls_have_line_numbers(self, make_py_file):
        """Verify each call-site entry includes a non-negative line number.

        @param make_py_file: Fixture that writes a temporary Python file.
        """
        from parsers.python_parser import parse_report

        path = make_py_file(
            "lines",
            "def run():\n    alpha()\n    beta()\n",
        )
        report = parse_report(path)
        for call in report["calls"]:
            assert "line" in call
            assert call["line"] >= 1

    def test_parse_report_calls_forwarded_via_parse_file_report(self, make_py_file):
        """Verify app.parse_file_report forwards call-site data for Python files.

        @param make_py_file: Fixture that writes a temporary Python file.
        """
        path = make_py_file(
            "fwd",
            "def do_something():\n    helper()\n",
        )
        report = app.parse_file_report(path)
        assert "calls" in report
        assert isinstance(report["calls"], list)


# ── TestCanonicalEndpoints ────────────────────────────────────────────────────


class TestCanonicalEndpoints:
    """CanonicalEndpoint records must be well-formed."""

    def test_endpoints_have_method_and_path(self):
        """Verify CanonicalEndpoint records always carry non-empty method and path."""
        from analysis.semantic_graph import (
            SemanticGraph,
            SemanticNode,
            NodeKind,
            Confidence,
            build_canonical_endpoints,
            make_node_id,
        )

        graph = SemanticGraph()
        route_id = make_node_id(NodeKind.ROUTE, "server.js", "GET:/api/health")
        graph.add_node(
            SemanticNode(
                id=route_id,
                kind=NodeKind.ROUTE,
                name="GET /api/health",
                file="server.js",
                line=10,
                parser="js",
                trust_level="moderate",
                confidence=0.8,
                evidence="app.get('/api/health', handler)",
                properties={"method": "GET", "path": "/api/health"},
            )
        )
        endpoints = build_canonical_endpoints(graph)
        assert len(endpoints) == 1
        ep = endpoints[0]
        assert ep.method == "GET"
        assert ep.path == "/api/health"

    def test_path_params_extracted(self):
        """Verify path parameters like :id and {name} are extracted correctly."""
        from analysis.semantic_graph import (
            SemanticGraph,
            SemanticNode,
            NodeKind,
            Confidence,
            build_canonical_endpoints,
            make_node_id,
        )

        graph = SemanticGraph()
        route_id = make_node_id(NodeKind.ROUTE, "routes.py", "GET:/users/:id/items/{name}")
        graph.add_node(
            SemanticNode(
                id=route_id,
                kind=NodeKind.ROUTE,
                name="GET /users/:id/items/{name}",
                file="routes.py",
                line=5,
                parser="python",
                trust_level="moderate",
                confidence=0.8,
                evidence="",
                properties={"method": "GET", "path": "/users/:id/items/{name}"},
            )
        )
        endpoints = build_canonical_endpoints(graph)
        assert len(endpoints) == 1
        ep = endpoints[0]
        assert "id" in ep.path_params
        assert "name" in ep.path_params


# ── TestOpenAPIExport ─────────────────────────────────────────────────────────


class TestOpenAPIExport:
    """build_openapi_31 must produce a valid OpenAPI 3.1 structure."""

    def _make_route_graph(self):
        """Build a minimal SemanticGraph with one route node for export tests.

        @returns: SemanticGraph with a single GET /api/items route node.
        """
        from analysis.semantic_graph import (
            SemanticGraph,
            SemanticNode,
            NodeKind,
            Confidence,
            make_node_id,
        )

        graph = SemanticGraph()
        route_id = make_node_id(NodeKind.ROUTE, "server.js", "GET:/api/items")
        graph.add_node(
            SemanticNode(
                id=route_id,
                kind=NodeKind.ROUTE,
                name="GET /api/items",
                file="server.js",
                line=20,
                parser="js",
                trust_level="moderate",
                confidence=0.8,
                evidence="router.get('/api/items', listItems)",
                properties={"method": "GET", "path": "/api/items"},
            )
        )
        return graph

    def test_openapi_has_required_fields(self):
        """Verify the OpenAPI export contains openapi, info, and paths keys."""
        from analysis.semantic_graph import build_openapi_31

        data = build_openapi_31(self._make_route_graph(), project_name="test-proj")
        assert data["openapi"].startswith("3.1")
        assert "info" in data
        assert "paths" in data
        assert "test-proj" in data["info"]["title"]

    def test_paths_include_detected_routes(self):
        """Verify detected route paths appear under the OpenAPI paths object."""
        from analysis.semantic_graph import build_openapi_31

        data = build_openapi_31(self._make_route_graph(), project_name="test")
        assert "/api/items" in data["paths"]

    def test_operations_have_operation_id(self):
        """Verify each path operation contains an operationId field."""
        from analysis.semantic_graph import build_openapi_31

        data = build_openapi_31(self._make_route_graph(), project_name="test")
        for path, methods in data["paths"].items():
            for method, operation in methods.items():
                if method.startswith("x-"):
                    continue
                assert "operationId" in operation, f"Missing operationId for {method.upper()} {path}"

    def test_export_graph_json_structure(self, extractor_root):
        """Verify export_graph_json returns the expected top-level keys.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from analysis.semantic_graph import build_semantic_graph, export_graph_json
        from scanner.report_contracts import as_file_report as _afr

        gi = walker.GitignoreFilter(extractor_root, root_only=True)
        files = walker.walk_project(extractor_root, gi)
        reports = []
        for abs_, rel in files:
            report = dict(eps.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            reports.append(_afr(report))
        graph = build_semantic_graph(reports, root=extractor_root)
        data = export_graph_json(graph, project_name="extractor")
        assert "schemaVersion" in data
        assert "project" in data
        assert "nodes" in data
        assert "edges" in data
        assert isinstance(data["nodes"], list)
        assert isinstance(data["edges"], list)


# ── TestGraphExportIntegration ────────────────────────────────────────────────


class TestGraphExportIntegration:
    """Full integration: graph JSON and OpenAPI exports must be internally consistent."""

    def _build_reports_and_graph(self, extractor_root):
        """Scan the extractor project and build both reports and a semantic graph.

        @param extractor_root: Absolute path to the extractor project root fixture.
        @returns: Tuple of (file_reports list, SemanticGraph).
        """
        from analysis.semantic_graph import build_semantic_graph
        from scanner.report_contracts import as_file_report as _afr

        gi = walker.GitignoreFilter(extractor_root, root_only=True)
        files = walker.walk_project(extractor_root, gi)
        reports = []
        for abs_, rel in files:
            report = dict(eps.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            reports.append(_afr(report))
        return reports, build_semantic_graph(reports, root=extractor_root)

    def test_graph_json_edges_reference_valid_nodes(self, extractor_root):
        """Verify every edge in the exported graph JSON has valid source and target node IDs.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from analysis.semantic_graph import export_graph_json

        _reports, graph = self._build_reports_and_graph(extractor_root)
        data = export_graph_json(graph, project_name="extractor")
        node_ids = {n["id"] for n in data["nodes"]}
        for edge in data["edges"]:
            assert edge["source"] in node_ids, f"Edge source missing from nodes: {edge['source']}"
            assert edge["target"] in node_ids, f"Edge target missing from nodes: {edge['target']}"

    def test_build_openapi_produces_valid_structure(self, extractor_root):
        """Verify build_openapi_31 produces a valid OpenAPI 3.1 document structure.

        @param extractor_root: Absolute path to the extractor project root fixture.
        """
        from analysis.semantic_graph import build_openapi_31

        _reports, graph = self._build_reports_and_graph(extractor_root)
        data = build_openapi_31(graph, project_name="extractor")
        assert data["openapi"].startswith("3.1")
        assert isinstance(data["paths"], dict)
        # Every path must start with /
        for path in data["paths"]:
            assert path.startswith("/"), f"OpenAPI path does not start with /: {path!r}"

    def test_cli_flags_produce_output_files(self, extractor_root, tmp_path):
        """Verify --graph-json and --openapi write valid JSON files to disk.

        @param extractor_root: Absolute path to the extractor project root fixture.
        @param tmp_path: pytest temporary directory fixture.
        """
        import json
        import subprocess
        import sys

        graph_out = str(tmp_path / "graph.json")
        openapi_out = str(tmp_path / "openapi.json")
        result = subprocess.run(
            [
                sys.executable, "-m", "app",
                "--root", extractor_root,
                "--output", str(tmp_path / "PROJECT_SPEC.md"),
                "--graph-json", graph_out,
                "--openapi", openapi_out,
            ],
            capture_output=True,
            text=True,
            cwd=extractor_root,
        )
        assert result.returncode == 0, f"CLI failed: {result.stderr}"
        with open(graph_out) as fh:
            graph_data = json.load(fh)
        with open(openapi_out) as fh:
            openapi_data = json.load(fh)
        assert "nodes" in graph_data
        assert "openapi" in openapi_data
