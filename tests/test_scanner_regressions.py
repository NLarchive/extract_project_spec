"""Behavioral regression checks for scanner policy and registry contracts."""
import builtins
import json

import pytest

from scanner import registry, report_diagnostics, trust_policy, walker


@pytest.mark.parametrize("score, expected", [(0.0, "low"), (0.699, "low"), (0.70, "moderate"), (0.849, "moderate"), (0.85, "high"), (1.0, "high")])
def test_trust_threshold_boundaries(score, expected):
    assert trust_policy._confidence_to_trust(score) == expected


def test_benchmark_blend_and_floor_are_applied(tmp_path, monkeypatch):
    directory = tmp_path / "benchmarks"
    directory.mkdir()
    (directory / "results.json").write_text(json.dumps({"parsers": {"custom": {"precision": 0.5, "recall": 0.5, "hits": 10, "misses": 10}}}), encoding="utf-8")
    (directory / "expectations.json").write_text(json.dumps({"parser_confidence_floors": {"custom": 0.7}}), encoding="utf-8")
    monkeypatch.setattr(trust_policy, "_benchmark_confidence_cache", None)
    monkeypatch.setattr(trust_policy, "_confidence_floor_cache", None)
    result = trust_policy.enrich_parser_metadata("custom", {"confidence": 0.8}, str(tmp_path))
    assert result["confidence"] == 0.7
    assert result["confidence_source"] == "benchmark-blend+floor"
    assert result["trust_level"] == "moderate"


def test_missing_yaml_overrides_measured_score_and_floor(monkeypatch, tmp_path):
    monkeypatch.setattr(trust_policy, "load_benchmark_confidence", lambda _: {"yaml_parser": 1.0})
    monkeypatch.setattr(trust_policy, "load_confidence_floors", lambda _: {"yaml_parser": 0.9})
    original = builtins.__import__
    def without_yaml(name, *args, **kwargs):
        if name == "yaml":
            raise ImportError("blocked for test")
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", without_yaml)
    result = trust_policy.enrich_parser_metadata("yaml_parser", {"confidence": 0.9}, str(tmp_path))
    assert (result["confidence"], result["confidence_source"], result["parser_mode"], result["trust_level"]) == (0.52, "fallback", "regex-fallback", "low")


@pytest.mark.parametrize("meta, defs, diagnostics, expected", [
    ({"format_detail": "json"}, [{"type": "json-key"}], [], "complete"),
    ({"format_detail": "json"}, [], [], "partial"),
    ({"format_detail": "json"}, [], [{"level": "error"}], "failed"),
    ({"format_detail": "yaml", "parser_mode": "regex-fallback"}, [{"type": "yaml-key"}], [], "partial"),
    ({"format_detail": "yaml", "parser_mode": "pyyaml"}, [{"type": "yaml-key"}], [], "complete"),
    ({"format_class": "template", "family": "code"}, [], [], "not-applicable"),
    ({"format_class": "template", "family": "markup"}, [], [], "partial"),
])
def test_completeness_gates(meta, defs, diagnostics, expected):
    assert report_diagnostics.evaluate_completeness("examples/example", meta, defs, diagnostics)["status"] == expected


def test_registration_override_keeps_dispatch_and_specs_consistent(monkeypatch):
    monkeypatch.setattr(registry, "_EXT_MAP", {})
    monkeypatch.setattr(registry, "_PARSER_SPECS", {})
    registry.register_parser([".ABC", ".def"], "first", {"confidence": 0.8})
    registry.register_parser([".abc"], "second", {"confidence": 0.9})
    assert registry._EXT_MAP == {".abc": "second", ".def": "first"}
    assert registry._PARSER_SPECS["first"]["extensions"] == [".def"]
    registry.register_parser([".xyz"], "first", {"confidence": 0.7})
    assert registry._EXT_MAP == {".abc": "second", ".xyz": "first"}
    assert registry._PARSER_SPECS["first"]["extensions"] == [".xyz"]


def test_gitignore_cascade_negation_root_only_and_default_skips(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("*.log\n!keep.log\n", encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    (project / "drop.log").write_text("drop", encoding="utf-8")
    (project / "keep.log").write_text("keep", encoding="utf-8")
    (project / "vendor").mkdir()
    (project / "vendor" / "hidden.py").write_text("pass", encoding="utf-8")
    cascade = walker.GitignoreFilter(str(project))
    files = {rel.replace("\\", "/") for _, rel in walker.walk_project(str(project), cascade)}
    assert "drop.log" not in files and "keep.log" in files and "vendor/hidden.py" not in files
    root_only = walker.GitignoreFilter(str(project), root_only=True)
    files = {rel.replace("\\", "/") for _, rel in walker.walk_project(str(project), root_only)}
    assert {"drop.log", "keep.log"} <= files


def test_registry_enriches_metadata_with_runtime_capability(monkeypatch):
    class FallbackParser:
        @staticmethod
        def capability_status():
            return {"warning": True, "code": "degraded", "message": "fallback active"}
    monkeypatch.setattr(registry, "_PARSER_SPECS", {"custom": {"confidence": 0.8, "extensions": [".x"]}})
    monkeypatch.setattr(registry, "_PARSER_CACHE", {"custom": FallbackParser()})
    monkeypatch.setattr(trust_policy, "load_benchmark_confidence", lambda _: {})
    monkeypatch.setattr(trust_policy, "load_confidence_floors", lambda _: {})
    metadata = registry.parser_spec_metadata("custom")
    assert metadata["module_name"] == "custom" and metadata["confidence_source"] == "static"
    assert metadata["trust_level"] == "moderate" and metadata["capability"]["code"] == "degraded"


def test_oversize_non_js_files_emit_diagnostics_and_count_as_zero_trust(tmp_path):
    from scanner.parser_dispatch import parse_file_report
    from reporting.markdown_sections import format_parser_trust_section
    path = tmp_path / "large.java"
    path.write_bytes(b" " * 300_001)
    report = parse_file_report(str(path))
    report["path"] = "large.java"
    assert report["parser"]["module_name"] == "java_parser"
    assert report["parser"]["confidence"] == 0.0
    assert any(item["code"] == "file-too-large" for item in report["diagnostics"])
    lines = "\n".join(format_parser_trust_section([report]))
    assert "java_parser" in lines and "0.00" in lines


def test_scan_limits_bound_files_bytes_and_exclude_generated_output(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    first = root / "a.py"
    second = root / "b.py"
    generated = root / "report.md"
    first.write_bytes(b"1234")
    second.write_bytes(b"56789")
    generated.write_bytes(b"x" * 50)
    gi = walker.GitignoreFilter(str(root), root_only=True)
    files = walker.walk_project(str(root), gi, max_files=2, max_total_bytes=9, exclude_paths=[str(generated)])
    assert {rel for _, rel in files} == {"a.py", "b.py"}
    with pytest.raises(ValueError, match="file limit"):
        walker.walk_project(str(root), gi, max_files=1, exclude_paths=[str(generated)])
    with pytest.raises(ValueError, match="total-byte limit"):
        walker.walk_project(str(root), gi, max_total_bytes=8, exclude_paths=[str(generated)])
    with pytest.raises(ValueError, match="positive"):
        walker.walk_project(str(root), gi, max_files=0)


def test_cli_limits_apply_to_tree_and_scan(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    root = tmp_path / "project"
    root.mkdir()
    (root / "a.py").write_bytes(b"pass\n")
    (root / "b.py").write_bytes(b"pass\n")
    app = Path(__file__).resolve().parents[1] / "app.py"
    command = [sys.executable, str(app), "--root", str(root), "--output", str(tmp_path / "out.md")]
    too_many = subprocess.run(command + ["--max-files", "1"], capture_output=True, text=True)
    too_large = subprocess.run(command + ["--max-total-bytes", "5"], capture_output=True, text=True)
    assert too_many.returncode != 0 and "file limit" in too_many.stderr
    assert too_large.returncode != 0 and "total-byte limit" in too_large.stderr
    assert subprocess.run(command + ["--max-files", "2", "--max-total-bytes", "10"], capture_output=True).returncode == 0


def test_api_scan_limit_validation_and_enforcement(tmp_path, monkeypatch):
    import api_server
    root = tmp_path / "project"
    root.mkdir()
    (root / "a.py").write_bytes(b"pass\n")
    (root / "b.py").write_bytes(b"pass\n")
    monkeypatch.setenv("MAP_PROJECT_ALLOWED_ROOT", str(root))
    payload = {"root": str(root), "include_structure": False, "include_exposure": False}
    with pytest.raises(ValueError, match="file limit"):
        api_server.scan_project_handler({}, {**payload, "max_files": 1})
    with pytest.raises(ValueError, match="total-byte limit"):
        api_server.scan_project_handler({}, {**payload, "max_total_bytes": 5})
    for invalid in (0, True, -1, api_server._MAX_SCAN_FILES + 1):
        with pytest.raises(ValueError, match="max_files"):
            api_server.scan_project_handler({}, {**payload, "max_files": invalid})
    assert api_server.scan_project_handler({}, {**payload, "max_files": 2, "max_total_bytes": 10})["files_indexed"] == 2


def test_trust_summary_does_not_hide_failed_file_behind_successful_file():
    from reporting.markdown_sections import format_parser_trust_section
    reports = [
        {"path": "good.java", "parser": {"module_name": "java_parser", "parser_mode": "regex", "trust_level": "high", "confidence": 0.8}},
        {"path": "large.java", "parser": {"module_name": "java_parser", "parser_mode": "unavailable", "trust_level": "low", "confidence": 0.0}},
    ]
    text = "\n".join(format_parser_trust_section(reports))
    assert "| java_parser | mixed | low | 0.40 | 2 |" in text


def test_api_walker_validates_paths_before_counting_target_bytes(monkeypatch):
    class IncludeAll:
        def maybe_load(self, directory):
            pass
        def is_ignored(self, path):
            return False
    monkeypatch.setattr(walker.os, "walk", lambda root: iter([(root, [], ["link.py"])]))
    calls = []
    monkeypatch.setattr(walker.os.path, "getsize", lambda path: calls.append(path))
    def reject(path):
        raise PermissionError("outside allowed root")
    with pytest.raises(PermissionError):
        walker.walk_project("root", IncludeAll(), max_total_bytes=100, validate_path=reject)
    assert calls == []
