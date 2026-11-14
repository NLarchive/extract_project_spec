"""Regression tests for public flow and API-surface heuristics."""
import json

import pytest

from analysis.api_surface import detect_cli_entries, identify_core_surface
from scanner.report_normalize import infer_flow, normalize_report


@pytest.mark.parametrize("name, expected", [
    ("read_file", "input"), ("loadUsers", "input"), ("fetch_by_id", "input"), ("scanningFiles", "input"),
    ("parse_cache_ref", "transform"), ("normalizeInput", "transform"), ("formattingOutput", "transform"),
    ("write_file", "state"), ("setValue", "state"), ("render_html", "output"),
    ("visit_AsyncFunctionDef", None), ("parser_cache_ref", None),
    ("download_file", None), ("setup", None), ("offset", None),
    ("_load_cascade", None), ("__setitem__", None),
])
def test_flow_uses_public_leading_verbs(name, expected):
    flow = infer_flow([{"name": name, "type": "function"}])
    assert [item["stage"] for item in flow] == ([expected] if expected else [])


def test_flow_never_classifies_types_nested_or_multiple_stages():
    defs = [{"name": "ParserMeta", "type": "class"},
            {"name": "load_private", "type": "function", "nested": True},
            {"name": "parse_cache_ref", "type": "function"},
            {"name": "parse_cache_ref", "type": "function"}]
    assert infer_flow(defs) == [{"stage": "transform", "signals": ["parse_cache_ref"]}]


def test_test_files_suppress_inferred_and_parser_provided_flow(tmp_path):
    directory = tmp_path / "tests"
    directory.mkdir()
    path = directory / "test_service.py"
    path.write_text("def load_state(): pass\n", encoding="utf-8")
    raw = {"defs": [{"name": "load_state", "type": "function"}],
           "flow": [{"stage": "state", "signals": ["load_state"]}]}
    assert normalize_report(str(path), raw)["flow"] == []


def test_core_surface_uses_public_callables_only():
    reports = [
        {"path": "types.py", "defs": [{"name": "ParserMeta", "type": "class", "bases": ["TypedDict"]}], "flow": [], "relations": []},
        {"path": "html.py", "defs": [{"name": "_slugify", "type": "function"}, {"name": "_badge", "type": "function"}], "flow": [{"stage": "output"}], "relations": []},
        {"path": "service.py", "defs": [{"name": "run", "type": "function"}, {"name": "_private", "type": "function"}], "flow": [{"stage": "output"}], "relations": []},
    ]
    candidates = identify_core_surface(reports)
    assert [item["file"] for item in candidates] == ["service.py"]
    assert candidates[0]["functions"] == ["run"] and candidates[0]["def_count"] == 1


def test_cli_helpers_require_an_explicit_manifest_entry(tmp_path):
    folder = tmp_path / "parsers"
    folder.mkdir()
    helper = folder / "js_ast_helper.mjs"
    helper.write_text("console.log(process.argv);\n", encoding="utf-8")
    cli = tmp_path / "cli.js"
    cli.write_text("console.log(process.argv);\n", encoding="utf-8")
    reports = [{"path": "parsers/js_ast_helper.mjs"}, {"path": "cli.js"}]
    assert [entry["file"] for entry in detect_cli_entries(str(tmp_path), reports)] == ["cli.js"]
    (tmp_path / "package.json").write_text(json.dumps({"bin": {"helper": "./parsers/js_ast_helper.mjs"}}), encoding="utf-8")
    assert {entry["file"] for entry in detect_cli_entries(str(tmp_path), reports)} == {"parsers/js_ast_helper.mjs", "cli.js"}


def test_declared_python_helper_is_recognized(tmp_path):
    helper = tmp_path / "_helper.py"
    helper.write_text("import argparse\nparser = argparse.ArgumentParser()\n", encoding="utf-8")
    reports = [{"path": "_helper.py"}]
    assert detect_cli_entries(str(tmp_path), reports) == []
    (tmp_path / "pyproject.toml").write_text('[project.scripts]\nhelper = "_helper:main"\n', encoding="utf-8")
    assert detect_cli_entries(str(tmp_path), reports) == [{"file": "_helper.py", "kind": "cli-argparse"}]


def test_declared_cli_does_not_need_inline_argument_parsing(tmp_path):
    (tmp_path / "_helper.py").write_text("def main():\n    pass\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project.scripts]\nhelper = "_helper:main"\n', encoding="utf-8")
    assert detect_cli_entries(str(tmp_path), [{"path": "_helper.py"}]) == [{"file": "_helper.py", "kind": "cli-declared"}]


def test_project_beneath_tests_ancestor_keeps_production_flow(tmp_path, monkeypatch):
    from api_server import _collect_file_reports
    project = tmp_path / "tests" / "project"
    src = project / "src"
    test_dir = project / "tests"
    src.mkdir(parents=True)
    test_dir.mkdir()
    (src / "service.py").write_text("def load_service():\n    pass\n", encoding="utf-8")
    (test_dir / "helpers.py").write_text("def load_fixture():\n    pass\n", encoding="utf-8")
    monkeypatch.setenv("MAP_PROJECT_ALLOWED_ROOT", str(project))
    reports = {r["path"]: r for r in _collect_file_reports(str(project))}
    assert reports["src/service.py"]["flow"] == [{"stage": "input", "signals": ["load_service"]}]
    assert reports["tests/helpers.py"]["flow"] == []


def test_flow_section_excludes_project_relative_test_paths():
    from reporting.markdown_sections import format_flow_section
    flow = [{"stage": "input", "signals": ["load_service"]}]
    lines = format_flow_section([("src/service.py", {"flow": flow}), ("tests/helpers.py", {"flow": flow})])
    assert any("src/service.py" in line for line in lines)
    assert not any("tests/helpers.py" in line for line in lines)


def test_cli_filters_only_tests_within_the_scanned_project(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    project = tmp_path / "tests" / "project"
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "src" / "service.py").write_text("def load_service():\n    pass\n", encoding="utf-8")
    (project / "tests" / "helpers.py").write_text("def load_fixture():\n    pass\n", encoding="utf-8")
    output = tmp_path / "spec.md"
    script = Path(__file__).resolve().parents[1] / "app.py"
    subprocess.run([sys.executable, str(script), "--root", str(project), "--output", str(output)], check=True, capture_output=True)
    result = output.read_text(encoding="utf-8")
    assert "flow from src/service.py:" in result
    assert "flow from tests/helpers.py:" not in result


def test_public_method_of_private_class_is_not_a_flow_signal():
    assert infer_flow([{"name": "load", "type": "method", "parent": "_Internal"}]) == []
