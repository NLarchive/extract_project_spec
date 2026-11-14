"""Integration and end-to-end tests for the main extractor application module."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from threading import Thread
from unittest.mock import patch

import pytest

import app
import api_server
import map_project as eps
import reporting.markdown_sections as markdown_sections
import scanner.parser_dispatch as dispatch
import scanner.registry as registry
import scanner.walker as walker

# Paths to the two real projects used for integration validation.
# Derived from this test file's own location so they work from any cwd.
_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_EXTRACTOR_ROOT = os.path.dirname(_TEST_DIR)           # tools/map_project/
_REPO_ROOT = walker._find_git_root(_EXTRACTOR_ROOT) or os.path.dirname(
    os.path.dirname(_EXTRACTOR_ROOT)
)                                                       # web-github-task-manager/
_HAS_MAIN_REPO = os.path.isfile(os.path.join(_REPO_ROOT, "server.js"))


@pytest.mark.integration
class AppIntegrationTests(unittest.TestCase):
    """Integration tests for parser dispatch and local formatting helpers."""

    def test_parse_file_imports_python_parser_from_parsers_subfolder(self):
        """Verify Python files are dispatched to the bundled Python parser."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "sample.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("""
CONSTANT = 42

def hello(name: str) -> str:
    return f'Hello {name}'
""")
            results = dispatch.parse_file(path)
            self.assertTrue(any(r["type"] == "function" and r["name"] == "hello" for r in results))
            self.assertTrue(any(r["type"] == "constant" and r["name"] == "CONSTANT" for r in results))

    def test_parse_file_imports_css_parser_and_extracts_selectors(self):
        """Verify CSS files are dispatched to the CSS parser and yield structure entries."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "style.css")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("""
:root {
    --brand-color: #0a0;
}

/* === Site layout === */

@mixin button($color) {
    color: $color;
}

button {
    display: inline-block;
}
""")
            results = dispatch.parse_file(path)
            types = {r["type"] for r in results}
            self.assertIn("css-variable", types)
            self.assertIn("mixin", types)
            self.assertIn("selector", types)

    def test_build_flat_listing_includes_directories_and_files(self):
        """Verify the flat listing includes both discovered directories and files."""
        with tempfile.TemporaryDirectory() as tempdir:
            os.makedirs(os.path.join(tempdir, "src", "app"), exist_ok=True)
            file_a = os.path.join(tempdir, "src", "app", "App.js")
            file_b = os.path.join(tempdir, "README.md")
            with open(file_a, "w", encoding="utf-8") as fh:
                fh.write("export class App {}\n")
            with open(file_b, "w", encoding="utf-8") as fh:
                fh.write("# README\n")
            gi = walker.GitignoreFilter(tempdir)
            listing = walker._build_flat_listing(tempdir, gi)
            self.assertIn(os.path.normpath("src"), listing)
            self.assertIn(os.path.join("src", "app"), listing)
            self.assertIn(os.path.join("src", "app", "App.js"), listing)
            self.assertIn(os.path.normpath("README.md"), listing)

    def test_build_folder_structure_lines_use_relative_paths(self):
        """Verify the rendered folder-structure lines use root-relative paths."""
        with tempfile.TemporaryDirectory() as tempdir:
            os.makedirs(os.path.join(tempdir, "src"), exist_ok=True)
            file_path = os.path.join(tempdir, "src", "App.js")
            with open(file_path, "w", encoding="utf-8") as fh:
                fh.write("export class App {}\n")

            gi = walker.GitignoreFilter(tempdir, root_only=True)
            listing = walker._build_folder_structure_lines(tempdir, gi)

            self.assertTrue(all(not os.path.isabs(item) for item in listing))
            self.assertIn("src", listing)
            self.assertIn("src/App.js", listing)

    def test_parse_file_report_adds_file_summary_relations_and_flow(self):
        """Verify parse_file_report fills summary, relations, and flow metadata."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "sample.js")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(
                    """/**
 * Coordinate loading and rendering for the sample module.
 */
import './dep.js';

export function loadTasks() {
    return [];
}

export function renderTasks(tasks) {
    return tasks;
}
"""
                )
            report = app.parse_file_report(path)
            self.assertEqual(report["file_summary"], "Coordinate loading and rendering for the sample module.")
            self.assertIn({"kind": "import", "target": "./dep.js"}, report["relations"])
            self.assertEqual([item["stage"] for item in report["flow"]], ["input", "output"])

    def test_parse_file_report_surfaces_json_diagnostics_and_parser_trust(self):
        """Verify malformed structured files surface diagnostics and parser metadata."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "broken.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('{"broken": }')

            report = app.parse_file_report(path)

            self.assertEqual(report["parser"]["module_name"], "json_parser")
            self.assertEqual(report["parser"]["trust_level"], "high")
            self.assertEqual(report["completeness"]["status"], "failed")
            self.assertTrue(any(item["code"] == "invalid-json" for item in report["diagnostics"]))
            self.assertTrue(any(item["type"] == "note" for item in report["defs"]))

    def test_parse_file_report_does_not_mark_code_examples_partial(self):
        """Verify code files under examples/templates are not flagged partial by template gates."""
        with tempfile.TemporaryDirectory() as tempdir:
            examples_dir = os.path.join(tempdir, "examples")
            os.makedirs(examples_dir, exist_ok=True)
            path = os.path.join(examples_dir, "demo.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(
                    '"""Example module."""\n\n'
                    'def parse_demo(value: str) -> str:\n'
                    '    """Return the provided demo value."""\n'
                    '    return value\n'
                )

            report = app.parse_file_report(path)

            self.assertEqual(report["completeness"]["status"], "not-applicable")

    def test_parse_file_report_detects_python_route_registry_endpoints(self):
        """Verify decorator-based Python routes are surfaced as provider endpoints."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "api_server.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(
                    'class Registry:\n'
                    '    def route(self, path, methods=None):\n'
                    '        def deco(fn):\n'
                    '            return fn\n'
                    '        return deco\n\n'
                    'api = Registry()\n\n'
                    '@api.route("/api/parse-file", methods=["POST"])\n'
                    'def parse_file():\n'
                    '    return {"status": "ok"}\n'
                )

            report = app.parse_file_report(path)

            self.assertIn({"method": "POST", "path": "/api/parse-file", "kind": "route"}, report["apis"])

    def test_docstring_checker_load_standards_merges_folder_scoped_overrides(self):
        """Verify folder-scoped standards override the baseline in nearest-first order."""
        import docstring.docstring_checker as docstring_checker

        if not getattr(docstring_checker, "_HAS_YAML", False):
            self.skipTest("PyYAML is not available in this environment")

        with tempfile.TemporaryDirectory() as tempdir:
            base_dir = os.path.join(tempdir, "docstring")
            nested_dir = os.path.join(tempdir, "pkg", "nested")
            os.makedirs(base_dir, exist_ok=True)
            os.makedirs(nested_dir, exist_ok=True)

            with open(os.path.join(base_dir, "standards.yaml"), "w", encoding="utf-8") as fh:
                fh.write(
                    "version: 'base'\n"
                    "rules:\n"
                    "  python:\n"
                    "    internal_requires: [summary]\n"
                )

            with open(os.path.join(nested_dir, ".docstring-standards.yaml"), "w", encoding="utf-8") as fh:
                fh.write(
                    "rules:\n"
                    "  python:\n"
                    "    internal_requires: [summary, params]\n"
                )

            sample_path = os.path.join(nested_dir, "module.py")
            with open(sample_path, "w", encoding="utf-8") as fh:
                fh.write("def demo():\n    return 1\n")

            standards = docstring_checker.load_standards(sample_path)
            self.assertEqual(standards["version"], "base")
            self.assertEqual(
                standards["rules"]["python"]["internal_requires"],
                ["summary", "params"],
            )

    def test_registry_docstring_checker_lazy_imports_once_when_missing(self):
        """Verify optional docstring checker import happens lazily and is cached when unavailable."""
        original_checker = getattr(registry, "_docstring_checker", None)
        original_has = getattr(registry, "_has_docstring_checker", False)
        original_loaded = getattr(registry, "_docstring_checker_loaded", False)
        try:
            registry._docstring_checker = None
            registry._has_docstring_checker = False
            registry._docstring_checker_loaded = False
            with patch("scanner.registry.importlib.import_module", side_effect=ImportError("missing")) as mocked:
                self.assertFalse(registry.has_docstring_checker())
                self.assertFalse(registry.has_docstring_checker())
                self.assertIsNone(registry.docstring_checker_module())
                self.assertEqual(mocked.call_count, 1)
                self.assertTrue(registry._docstring_checker_loaded)
        finally:
            registry._docstring_checker = original_checker
            registry._has_docstring_checker = original_has
            registry._docstring_checker_loaded = original_loaded

    def test_parse_file_report_strips_python_docstring_banner_lines(self):
        """Verify Python module summaries drop filename banner lines from docstrings."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "sample.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(
                    '"""sample.py\nSummarize the module without leaking the filename banner.\n"""\n\nVALUE = 1\n'
                )
            report = app.parse_file_report(path)
            self.assertEqual(report["file_summary"], "Summarize the module without leaking the filename banner.")

    def test_format_file_section_renders_file_summary(self):
        """Verify file sections render an inferred file-summary line when present."""
        section = markdown_sections.format_file_section(
            "sample.py",
            {
                "defs": [
                    {
                        "name": "hello",
                        "type": "function",
                        "parent": "",
                        "signature": "def hello()",
                        "docstring": "Say hello.",
                        "line": 1,
                    }
                ],
                "file_summary": "Module summary.",
                "relations": [],
                "flow": [],
            },
        )
        self.assertIn("    [file-summary] Module summary.", section)

    def test_format_missing_docs_section_lists_missing_symbols(self):
        """Verify the missing-docs audit output includes only symbols without docstrings."""
        section = markdown_sections.format_missing_docs_section(
            [
                (
                    "tests/e2e/module-navigation.spec.js",
                    {
                        "file_summary": "End-to-end validation for synchronized module navigation between list and graph views.",
                        "defs": [
                            {
                                "name": "TIMEOUT",
                                "type": "constant",
                                "parent": "",
                                "signature": "const TIMEOUT",
                                "docstring": "",
                                "line": 5,
                            },
                            {
                                "name": "waitForAppReady",
                                "type": "function",
                                "parent": "",
                                "signature": "function waitForAppReady(page)",
                                "docstring": "",
                                "line": 7,
                            },
                            {
                                "name": "module navigation sync",
                                "type": "describe",
                                "parent": "",
                                "signature": None,
                                "docstring": "",
                                "line": 9,
                            },
                        ],
                    },
                )
            ],
            missing_label="docstring: none",
        )
        self.assertIn("structure from tests/e2e/module-navigation.spec.js:", section)
        self.assertIn("    [file-summary] End-to-end validation for synchronized module navigation between list and graph views.", section)
        self.assertIn("    const TIMEOUT  «docstring: none»", section)
        self.assertIn("    function waitForAppReady(page)  «docstring: none»", section)
        self.assertIn("    [describe] module navigation sync  «docstring: none»", section)

    def test_gitignore_filter_can_limit_rules_to_requested_root(self):
        """Verify root-only gitignore loading ignores parent rules outside the target root."""
        with tempfile.TemporaryDirectory() as tempdir:
            parent_gitignore = os.path.join(tempdir, ".gitignore")
            child_root = os.path.join(tempdir, "extractor")
            os.makedirs(child_root, exist_ok=True)
            os.makedirs(os.path.join(tempdir, ".git"), exist_ok=True)
            child_file = os.path.join(child_root, "keep.py")
            with open(parent_gitignore, "w", encoding="utf-8") as fh:
                fh.write("extractor\n")
            with open(child_file, "w", encoding="utf-8") as fh:
                fh.write("print('ok')\n")

            inherited = walker.GitignoreFilter(child_root)
            scoped = walker.GitignoreFilter(child_root, root_only=True)

            self.assertTrue(inherited.is_ignored(child_root))
            self.assertFalse(scoped.is_ignored(child_file))

    def test_public_api_exports_versioned_surface(self):
        """Verify the public package surface exports the documented API."""
        from scanner.version import VERSION
        self.assertEqual(eps.VERSION, VERSION)
        self.assertIs(eps.parse_file_report, app.parse_file_report)
        self.assertIs(eps.serve_api, api_server.serve_api)
        self.assertIs(eps.build_service_openapi, api_server.build_service_openapi)
        self.assertFalse(hasattr(app, "build_structure_json"))
        self.assertFalse(hasattr(app, "parse_file"))
        self.assertFalse(hasattr(app, "register_parser"))

    def test_register_parser_supports_custom_toml_plugin(self):
        """Verify third-party parsers can register without editing core dicts directly."""
        import importlib

        with tempfile.TemporaryDirectory() as tempdir:
            parser_path = os.path.join(tempdir, "temp_toml_parser.py")
            sample_path = os.path.join(tempdir, "sample.toml")
            with open(parser_path, "w", encoding="utf-8") as fh:
                fh.write(
                    "def parse(file_path):\n"
                    "    return [{\n"
                    "        'name': 'title',\n"
                    "        'type': 'toml-key',\n"
                    "        'parent': '',\n"
                    "        'signature': 'demo',\n"
                    "        'docstring': '',\n"
                    "        'line': 1,\n"
                    "    }]\n"
                )
            with open(sample_path, "w", encoding="utf-8") as fh:
                fh.write('title = "demo"\n')

            sys.path.insert(0, tempdir)
            try:
                importlib.invalidate_caches()
                registry.register_parser(
                    [".toml"],
                    "temp_toml_parser",
                    {
                        "source": "temp_toml_parser.py",
                        "family": "data",
                        "format_class": "config",
                        "format_detail": "toml",
                        "parser_mode": "tomllib",
                        "trust_level": "high",
                        "confidence": 0.91,
                        "summary": "Temporary TOML parser for integration tests.",
                    },
                )
                defs = dispatch.parse_file(sample_path)
                self.assertTrue(any(item["name"] == "title" for item in defs))
            finally:
                registry.ext_map_ref().pop(".toml", None)
                registry.parser_cache_ref().pop("temp_toml_parser", None)
                registry.parser_specs_ref().pop("temp_toml_parser", None)
                sys.path.remove(tempdir)

    def test_fail_on_guarded_cli_returns_non_zero(self):
        """Verify --fail-on-guarded exits non-zero for low-confidence parser outputs."""
        with tempfile.TemporaryDirectory() as tempdir:
            css_path = os.path.join(tempdir, "style.css")
            out_path = os.path.join(tempdir, "PROJECT_SPEC.md")
            with open(css_path, "w", encoding="utf-8") as fh:
                fh.write("button { color: red; }\n")

            completed = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import runpy, scanner.registry as r; r._FAIL_ON_GUARDED_THRESHOLD = 0.99; runpy.run_path('app.py', run_name='__main__')",
                    "--root",
                    tempdir,
                    "--output",
                    out_path,
                    "--fail-on-guarded",
                ],
                capture_output=True,
                text=True,
                cwd=_EXTRACTOR_ROOT,
            )

            self.assertEqual(completed.returncode, 2)
            self.assertIn("low-confidence parser results", completed.stderr)

    def test_output_html_writes_self_contained_report(self):
        """Verify --output-html emits a self-contained HTML report with anchors and trust badges."""
        with tempfile.TemporaryDirectory() as tempdir:
            js_path = os.path.join(tempdir, "module.js")
            markdown_path = os.path.join(tempdir, "PROJECT_SPEC.md")
            html_path = os.path.join(tempdir, "report.html")
            with open(js_path, "w", encoding="utf-8") as fh:
                fh.write(
                    "/** Demo module. */\n"
                    "export function loadData() { return []; }\n"
                )

            completed = subprocess.run(
                [
                    sys.executable,
                    os.path.join(_EXTRACTOR_ROOT, "app.py"),
                    "--root",
                    tempdir,
                    "--output",
                    markdown_path,
                    "--output-html",
                    html_path,
                ],
                capture_output=True,
                text=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            with open(html_path, "r", encoding="utf-8") as fh:
                html_text = fh.read()
            self.assertIn("<!doctype html>", html_text.lower())
            self.assertIn('id="folder-structure"', html_text)
            self.assertIn('id="file-structures"', html_text)
            self.assertIn("trust-badge", html_text)

    def test_run_cli_assembles_single_section_bundle(self):
        """Verify run_cli constructs exactly one SectionBundle and passes it to render_html_report."""
        from unittest.mock import patch
        from cli.runner import run_cli
        from scanner.report_contracts import SectionBundle

        with tempfile.TemporaryDirectory() as tempdir:
            py_path = os.path.join(tempdir, "sample.py")
            with open(py_path, "w", encoding="utf-8") as fh:
                fh.write('"""Module docstring."""\n\ndef hello():\n    """Say hello."""\n    pass\n')
            html_path = os.path.join(tempdir, "report.html")
            md_path = os.path.join(tempdir, "PROJECT_SPEC.md")

            captured = []

            def _fake_render(bundle):
                captured.append(bundle)
                return "<html></html>"

            with patch("cli.runner.render_html_report", side_effect=_fake_render):
                run_cli([
                    "--root", tempdir,
                    "--output", md_path,
                    "--output-html", html_path,
                ])

            self.assertEqual(len(captured), 1, "render_html_report must be called exactly once")
            self.assertIsInstance(captured[0], SectionBundle)
            self.assertTrue(os.path.exists(md_path))

    def test_api_server_health_endpoint(self):
        """Verify the stdlib API server responds on its health endpoint."""
        server = api_server.ThreadingHTTPServer(("127.0.0.1", 0), api_server.ApiRequestHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health") as response:
                payload = json.load(response)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["service"], "map_project")

    def test_api_server_scan_endpoint_returns_structure(self):
        """Verify the stdlib API scan endpoint returns a structure payload."""
        server = api_server.ThreadingHTTPServer(("127.0.0.1", 0), api_server.ApiRequestHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            body = json.dumps(
                {
                    "root": _EXTRACTOR_ROOT,
                    "include_structure": True,
                    "include_exposure": False,
                }
            ).encode("utf-8")
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/scan",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request) as response:
                payload = json.load(response)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.assertEqual(payload["project"], os.path.basename(_EXTRACTOR_ROOT))
        self.assertIn("structure", payload)

    def test_api_server_scan_endpoint_rejects_roots_outside_allowlist(self):
        """Verify API scan returns 403 when root escapes configured allowlist."""
        with tempfile.TemporaryDirectory() as tempdir:
            allowed_root = os.path.join(tempdir, "allowed")
            blocked_root = os.path.join(tempdir, "blocked")
            os.makedirs(allowed_root, exist_ok=True)
            os.makedirs(blocked_root, exist_ok=True)

            server = api_server.ThreadingHTTPServer(("127.0.0.1", 0), api_server.ApiRequestHandler)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                body = json.dumps(
                    {
                        "root": blocked_root,
                        "include_structure": False,
                        "include_exposure": False,
                    }
                ).encode("utf-8")
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/scan",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with patch.dict(os.environ, {"MAP_PROJECT_ALLOWED_ROOT": allowed_root}):
                    with self.assertRaises(urllib.error.HTTPError) as exc_info:
                        urllib.request.urlopen(request)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

            self.assertEqual(exc_info.exception.code, 403)
            payload = json.loads(exc_info.exception.read().decode("utf-8"))
            self.assertEqual(payload.get("error"), "forbidden")

    def test_format_parser_trust_section_lists_unsupported_extensions(self):
        """Verify parser trust section includes unsupported extension breakdown and sample paths."""
        lines = markdown_sections.format_parser_trust_section(
            [
                {"path": "src/feature.custom", "defs": [], "parser": {}, "diagnostics": [], "completeness": {}},
                {"path": "tmp/unknown.bin", "defs": [], "parser": {}, "diagnostics": [], "completeness": {}},
            ]
        )
        text = "\n".join(lines)
        self.assertIn("[unsupported-detail] extension breakdown:", text)
        self.assertIn(".custom: 1 files", text)
        self.assertIn(".bin: 1 files", text)
        self.assertIn("src/feature.custom", text)

    def test_service_openapi_matches_committed_contract(self):
        """Verify build_service_openapi() output matches the committed openapi.json with no drift."""
        committed_path = os.path.join(_EXTRACTOR_ROOT, "openapi.json")
        with open(committed_path, encoding="utf-8") as fh:
            committed = json.load(fh)
        generated = api_server.build_service_openapi()
        committed_norm = json.dumps(committed, sort_keys=True)
        generated_norm = json.dumps(generated, sort_keys=True)
        self.assertEqual(
            generated_norm,
            committed_norm,
            "openapi.json is out of sync with build_service_openapi().\n"
            "Regenerate it via: python -c \"import json, api_server; "
            "open('openapi.json','w').write(json.dumps(api_server.build_service_openapi(), indent=2))\"",
        )

    def test_cli_list_unsupported_prints_paths(self):
        """Verify --list-unsupported prints unsupported files discovered during scan."""
        with tempfile.TemporaryDirectory() as tempdir:
            out_path = os.path.join(tempdir, "PROJECT_SPEC.md")
            with open(os.path.join(tempdir, "known.py"), "w", encoding="utf-8") as fh:
                fh.write("def ok():\n    return 1\n")
            with open(os.path.join(tempdir, "unknown.xyz"), "w", encoding="utf-8") as fh:
                fh.write("opaque content\n")

            completed = subprocess.run(
                [
                    sys.executable,
                    os.path.join(_EXTRACTOR_ROOT, "app.py"),
                    "--root",
                    tempdir,
                    "--output",
                    out_path,
                    "--list-unsupported",
                ],
                capture_output=True,
                text=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("Unsupported files:", completed.stdout)
            self.assertIn("unknown.xyz", completed.stdout)


# ══════════════════════════════════════════════════════════════════════════════
# Real-project integration tests
# Tests in this class run the extractor against the two actual workspace
# projects so all four spec sections can be validated end-to-end:
#   1. Folder listing  (deterministic – filesystem)
#   2. File structures (deterministic – parser AST/regex)
#   3. Relations       (heuristic – import/require regex)
#   4. Flow            (heuristic – symbol-name keyword matching)
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integration
class RealProjectIntegrationTests(unittest.TestCase):
    """End-to-end integration tests against the real workspace projects."""

    def setUp(self):
        """Skip sibling-repository integration tests when only the extractor workspace is available."""
        if "main_repo" in self._testMethodName and not _HAS_MAIN_REPO:
            self.skipTest("Main repository fixture is not present in this workspace")

    # ── Main repo ─────────────────────────────────────────────────────────

    def test_main_repo_walk_indexes_substantial_file_count(self):
        """walk_project on the repo root should return many files."""
        gi = walker.GitignoreFilter(_REPO_ROOT)
        files = walker.walk_project(_REPO_ROOT, gi)
        self.assertGreater(len(files), 50, "Expected more than 50 files in the main repo")

    def test_main_repo_flat_listing_contains_known_files(self):
        """The flat listing for the repo root includes key project files."""
        gi = walker.GitignoreFilter(_REPO_ROOT)
        listing = walker._build_flat_listing(_REPO_ROOT, gi)
        normed = {p.replace("\\", "/") for p in listing}
        self.assertIn("server.js", normed)
        self.assertIn("public/scripts/task-manager-app.js", normed)
        self.assertIn("public/scripts/task-database.js", normed)

    def test_main_repo_server_js_relations_detect_requires(self):
        """parse_file_report on server.js detects the CommonJS require() calls."""
        server_js = os.path.join(_REPO_ROOT, "server.js")
        report = app.parse_file_report(server_js)
        require_targets = {r["target"] for r in report["relations"] if r["kind"] == "require"}
        self.assertIn("http", require_targets)
        self.assertIn("fs", require_targets)
        self.assertIn("path", require_targets)

    def test_main_repo_server_js_flow_has_input_and_state_stages(self):
        """server.js has read* functions (input) and write* functions (state)."""
        server_js = os.path.join(_REPO_ROOT, "server.js")
        report = app.parse_file_report(server_js)
        stages = {item["stage"] for item in report["flow"]}
        self.assertIn("input", stages, "Expected 'input' stage from readJsonFile/readBody in server.js")
        self.assertIn("state", stages, "Expected 'state' stage from writeProjectPayload/writeStateFiles in server.js")

    def test_main_repo_task_database_js_has_known_function(self):
        """parse_file_report on task-database.js finds inferProjectIdFromTasksFile."""
        task_db = os.path.join(_REPO_ROOT, "public", "scripts", "task-database.js")
        report = app.parse_file_report(task_db)
        names = {d["name"] for d in report["defs"]}
        self.assertIn("inferProjectIdFromTasksFile", names)

    # ── Extractor project ─────────────────────────────────────────────────

    def test_extractor_root_only_walk_finds_app_py(self):
        """walk_project with root_only=True finds app.py despite parent .gitignore."""
        gi = walker.GitignoreFilter(_EXTRACTOR_ROOT, root_only=True)
        files = walker.walk_project(_EXTRACTOR_ROOT, gi)
        rel_paths = {rel.replace("\\", "/") for _, rel in files}
        self.assertIn("app.py", rel_paths)

    def test_extractor_app_py_relations_include_module_boundary_imports(self):
        """parse_file_report on app.py detects imports that reflect module boundaries."""
        app_py = os.path.join(_EXTRACTOR_ROOT, "app.py")
        report = app.parse_file_report(app_py)
        import_targets = {
            r["target"]
            for r in report["relations"]
            if r["kind"] in ("import", "import-from")
        }
        self.assertIn("scanner.walker", import_targets)
        self.assertIn("scanner.parser_dispatch", import_targets)
        self.assertIn("cli.runner", import_targets)

    def test_extractor_app_py_flow_has_transform_stage(self):
        """app.py should only expose transform-oriented compatibility wrappers."""
        app_py = os.path.join(_EXTRACTOR_ROOT, "app.py")
        report = app.parse_file_report(app_py)
        stages = {item["stage"] for item in report["flow"]}
        self.assertIn("transform", stages)

    def test_extractor_parent_gitignore_blocks_without_root_only(self):
        """Without root_only=True the parent .gitignore blocks the extractor directory."""
        git_root = walker._find_git_root(_EXTRACTOR_ROOT)
        if not git_root or os.path.normcase(git_root) == os.path.normcase(_EXTRACTOR_ROOT):
            self.skipTest("No parent git root with inherited .gitignore rules in this workspace")
        gi_inherited = walker.GitignoreFilter(_EXTRACTOR_ROOT)
        self.assertTrue(
            gi_inherited.is_ignored(_EXTRACTOR_ROOT),
            "Expected parent .gitignore to ignore the extractor root when root_only=False",
        )

    def test_extractor_root_only_does_not_block_app_py(self):
        """With root_only=True the parent .gitignore rule is ignored so app.py is accessible."""
        gi_scoped = walker.GitignoreFilter(_EXTRACTOR_ROOT, root_only=True)
        app_py = os.path.join(_EXTRACTOR_ROOT, "app.py")
        self.assertFalse(
            gi_scoped.is_ignored(app_py),
            "Expected app.py to NOT be ignored when root_only=True",
        )

    # ── End-to-end spec generation ────────────────────────────────────────

    def test_spec_generation_for_extractor_emits_all_four_sections(self):
        """Full spec generation for the extractor project produces all four sections."""
        gi = walker.GitignoreFilter(_EXTRACTOR_ROOT, root_only=True)
        files = walker.walk_project(_EXTRACTOR_ROOT, gi)

        file_reports = [(rel, app.parse_file_report(abs_)) for abs_, rel in files]

        # 1. Folder listing contains app.py
        listing = walker._build_flat_listing(_EXTRACTOR_ROOT, gi)
        normed = {p.replace("\\", "/") for p in listing}
        self.assertIn("app.py", normed)

        rel_listing = walker._build_folder_structure_lines(_EXTRACTOR_ROOT, gi)
        self.assertIn("app.py", rel_listing)

        # 2. File structures: app.py defs include known symbols
        app_report = next((r for rel, r in file_reports if rel.replace("\\", "/") == "app.py"), None)
        self.assertIsNotNone(app_report, "app.py should be present in file_reports")
        def_names = {d["name"] for d in app_report["defs"]}
        self.assertIn("parse_file_report", def_names)
        self.assertIn("GitignoreFilter", def_names)

        # 3. Relations section is non-empty and has the section header
        relation_lines = markdown_sections.format_relations_section(file_reports)
        self.assertTrue(len(relation_lines) > 0, "Expected non-empty relations section")
        self.assertIn("## Relations structure", relation_lines)

        # 4. Flow section is non-empty and has the section header
        flow_lines = markdown_sections.format_flow_section(file_reports)
        self.assertTrue(len(flow_lines) > 0, "Expected non-empty flow section")
        self.assertIn("## Flow structure", flow_lines)

        typed_reports = [dict(report, path=rel) for rel, report in file_reports]
        api_lines = markdown_sections.format_api_section(typed_reports, root=_EXTRACTOR_ROOT)
        self.assertIn("## API endpoints", api_lines)

        parser_lines = markdown_sections.format_parser_trust_section(file_reports)
        parser_text = "\n".join(parser_lines)
        self.assertIn("## Parser trust", parser_lines)
        self.assertIn("| parser | mode | trust | avg confidence | files |", parser_text)

        benchmark_lines = markdown_sections.format_benchmarks_section(_EXTRACTOR_ROOT)
        self.assertIn("## Benchmarks", benchmark_lines)

        task_lines = markdown_sections.format_project_tasks_section(_EXTRACTOR_ROOT)
        self.assertIn("## Project tasks", task_lines)

        docs_lines = markdown_sections.format_docstring_audit_section(file_reports)
        self.assertIn("## Docstring audit", docs_lines)

        # Sanity: at least 5 files indexed
        self.assertGreaterEqual(len(file_reports), 5)

    def test_cli_generated_spec_for_extractor_contains_app_and_core_sections(self):
        """CLI-generated spec for the extractor root should include app.py and all major sections."""
        with tempfile.TemporaryDirectory() as tempdir:
            out_path = os.path.join(tempdir, "PROJECT_SPEC.md")
            completed = subprocess.run(
                [
                    sys.executable,
                    os.path.join(_EXTRACTOR_ROOT, "app.py"),
                    "--root",
                    _EXTRACTOR_ROOT,
                    "--output",
                    out_path,
                ],
                capture_output=True,
                text=True,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            with open(out_path, "r", encoding="utf-8") as fh:
                text = fh.read()

            self.assertIn("structure from app.py:", text)
            self.assertIn("## Relations structure", text)
            self.assertIn("## Flow structure", text)
            self.assertIn("## API endpoints", text)
            # Parser trust, benchmarks, and tasks are opt-in (--include-parser-trust etc.)
            self.assertNotIn("## Parser trust", text)

    def test_section_formatters_render_fallback_text_when_empty(self):
        """Section formatters should still emit section headers when no data is detected."""
        empty_reports: list[tuple[str, dict]] = []

        relation_lines = markdown_sections.format_relations_section(empty_reports)
        self.assertIn("## Relations structure", relation_lines)
        self.assertIn("No relations detected.", relation_lines)

        flow_lines = markdown_sections.format_flow_section(empty_reports)
        self.assertIn("## Flow structure", flow_lines)
        self.assertIn("No flow stages detected.", flow_lines)

        api_lines = markdown_sections.format_api_section(empty_reports)
        self.assertIn("## API endpoints", api_lines)
        self.assertIn("No API endpoints detected.", api_lines)

    def test_spec_generation_for_main_repo_writes_valid_markdown(self):
        """Spec generated for the main repo contains expected Markdown headers."""
        gi = walker.GitignoreFilter(_REPO_ROOT)
        files = walker.walk_project(_REPO_ROOT, gi)
        file_reports = [(rel, app.parse_file_report(abs_)) for abs_, rel in files]

        relation_lines = markdown_sections.format_relations_section(file_reports)
        flow_lines = markdown_sections.format_flow_section(file_reports)
        api_lines = markdown_sections.format_api_section(file_reports)
        focus_lines = markdown_sections.format_project_focus_section(file_reports)

        self.assertIn("## Relations structure", relation_lines)
        self.assertIn("## Flow structure", flow_lines)
        self.assertIn("## API endpoints", api_lines)
        self.assertIn("## Project focus", focus_lines)

        # Verify server.js appears in at least one of the sections
        relation_text = "\n".join(relation_lines)
        flow_text = "\n".join(flow_lines)
        api_text = "\n".join(api_lines)
        focus_text = "\n".join(focus_lines)
        self.assertIn("server.js", relation_text + flow_text)
        self.assertIn("[core-root] public/ — primary shipped web application", focus_text)
        self.assertIn("server.js — local dev server and API bridge", focus_text)
        self.assertIn("public/scripts/task-manager-app.js", focus_text)
        self.assertIn("public/scripts/task-database.js", focus_text)
        self.assertIn("api posture:", api_text)
        self.assertIn("public/api/ is documentation-only", api_text)
        self.assertIn("no item-level POST/PATCH/DELETE task endpoints were detected", api_text)
        self.assertIn("api from server.js:", api_text)
        self.assertIn("[route] GET /api/projects", api_text)
        self.assertIn("[route] PUT /api/tasks", api_text)
        self.assertNotIn("api from public/scripts/task-manager-app.js:", api_text)
        self.assertNotIn("api from public/scripts/task-database.js:", api_text)

    # ── build_structure_json ──────────────────────────────────────────────

    def test_build_structure_json_for_extractor_produces_valid_graph(self):
        """build_structure_json returns career-schema-compatible output."""
        gi = walker.GitignoreFilter(_EXTRACTOR_ROOT, root_only=True)
        files = walker.walk_project(_EXTRACTOR_ROOT, gi)
        file_reports = []
        for abs_, rel in files:
            report = dict(app.parse_file_report(abs_))
            report["path"] = rel.replace("\\", "/")
            file_reports.append(report)
        result = eps.build_structure_json(file_reports, project_name="map_project")

        # Career schema keys
        self.assertIn("rawNodes", result)
        self.assertIn("rawRelationships", result)
        self.assertIn("details", result)
        self.assertIsInstance(result["rawNodes"], list)
        self.assertIsInstance(result["rawRelationships"], list)

        # Root node exists
        root_ids = [n["id"] for n in result["rawNodes"] if n["id"] == "root"]
        self.assertEqual(len(root_ids), 1)

        # Directory nodes exist
        dir_nodes = [n for n in result["rawNodes"] if n["id"].startswith("dir:")]
        self.assertGreater(len(dir_nodes), 0)

        # File nodes exist, including app.py (via root_only)
        file_nodes = [n for n in result["rawNodes"] if n["id"].startswith("file:")]
        self.assertGreater(len(file_nodes), 5)
        file_ids = {n["id"] for n in file_nodes}
        self.assertIn("file:app.py", file_ids)
        app_node = next(n for n in file_nodes if n["id"] == "file:app.py")
        self.assertIn("parserMode", app_node["properties"])
        self.assertIn("parserTrust", app_node["properties"])
        self.assertIn("completeness", app_node["properties"])

        # Every node has required fields
        for node in result["rawNodes"]:
            self.assertIn("id", node)
            self.assertIn("labels", node)
            self.assertIn("properties", node)
            self.assertIn("name", node["properties"])
            self.assertIn("layer", node["properties"])

    def test_build_structure_json_flow_only_callable_types(self):
        """After the flow fix, constants must not appear as flow signals."""
        gi = walker.GitignoreFilter(_EXTRACTOR_ROOT, root_only=True)
        files = walker.walk_project(_EXTRACTOR_ROOT, gi)
        for abs_, rel in files:
            if rel.replace("\\", "/") == "parsers/js_parser.py":
                report = app.parse_file_report(abs_)
                stages = {item["stage"] for item in report["flow"]}
                # _EXPORT_CONST_RE should NOT trigger output stage
                self.assertNotIn("output", stages, "Constants should not trigger flow stages")
                break

    def test_format_file_section_shows_missing_file_docstring(self):
        """A code file without a module docstring should emit the missing-docstring label."""
        section = markdown_sections.format_file_section(
            "sample.js",
            {
                "defs": [
                    {
                        "name": "foo",
                        "type": "function",
                        "parent": "",
                        "signature": "function foo()",
                        "docstring": "",
                        "line": 1,
                    }
                ],
                "file_summary": "",
                "relations": [],
                "flow": [],
            },
        )
        self.assertTrue(
            any("No top-level file docstring detected" in line for line in section),
            f"Expected missing-docstring label in file section; got: {section}",
        )

    def test_parse_file_report_detects_api_endpoints(self):
        """Express-style routes in a JS file are extracted as provider endpoints."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "routes.js")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("app.get('/api/items', (req, res) => { res.json([]); });\n")
            report = app.parse_file_report(path)
            self.assertIn(
                {"method": "GET", "path": "/api/items", "kind": "route"},
                report.get("apis", []),
            )

    def test_parse_file_report_detects_raw_node_route_methods(self):
        """Raw Node route guards infer concrete HTTP methods for a single path."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "server.js")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(
                    "if (pathname === '/api/tasks') {\n"
                    "  if (req.method === 'GET') return sendJson(res, 200, {});\n"
                    "  if (req.method === 'PUT') return sendJson(res, 200, {});\n"
                    "}\n"
                )
            report = app.parse_file_report(path)
            endpoints = report.get("apis", [])
            self.assertIn({"method": "GET", "path": "/api/tasks", "kind": "route"}, endpoints)
            self.assertIn({"method": "PUT", "path": "/api/tasks", "kind": "route"}, endpoints)

    def test_parse_file_report_ignores_js_fetch_calls_for_api_endpoints(self):
        """Client fetch() calls are not rendered as provider endpoints."""
        with tempfile.TemporaryDirectory() as tempdir:
            path = os.path.join(tempdir, "client.js")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("async function load() { return fetch('/api/data'); }\n")
            report = app.parse_file_report(path)
            self.assertEqual(report.get("apis", []), [])


if __name__ == "__main__":
    unittest.main()
