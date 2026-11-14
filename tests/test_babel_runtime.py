"""Runtime and batch contracts for the bundled Babel parser."""
import subprocess
from pathlib import Path

import pytest

from parsers import js_parser
from scanner.parser_dispatch import parse_file_report


def test_batch_matches_single_and_does_not_leak_state(tmp_path):
    first = tmp_path / "first.js"
    second = tmp_path / "second.ts"
    first.write_text("export const first = () => second();\n", encoding="utf-8")
    second.write_text("export function second(): number { return 1; }\n", encoding="utf-8")
    paths = [str(first), str(second), str(first)]
    result = js_parser.parse_reports(paths)
    assert result == [js_parser.parse_report(path) for path in paths]
    assert {entry["name"] for entry in result[1]["defs"]} == {"second"}
    assert js_parser.parse_reports([]) == []


def test_node_absence_lowers_file_trust_and_is_diagnostic(monkeypatch, tmp_path):
    path = tmp_path / "valid.js"
    path.write_text("export function f() {}\n", encoding="utf-8")
    def missing(*args, **kwargs):
        raise FileNotFoundError("node not found")
    monkeypatch.setattr(js_parser.subprocess, "run", missing)
    report = parse_file_report(str(path))
    assert any(item["code"] == "js-runtime-unavailable" for item in report["diagnostics"])
    assert report["parser"]["trust_level"] == "low"
    assert report["parser"]["confidence"] == 0.0
    assert report["parser"]["parser_mode"] == "unavailable"


def test_helper_timeout_lowers_file_trust(monkeypatch, tmp_path):
    path = tmp_path / "slow.js"
    path.write_text("export function f() {}\n", encoding="utf-8")
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="node", timeout=kwargs["timeout"])
    monkeypatch.setattr(js_parser.subprocess, "run", timeout)
    report = parse_file_report(str(path))
    assert any(item["code"] == "js-parser-timeout" for item in report["diagnostics"])
    assert report["parser"]["confidence"] == 0.0


def test_missing_bundled_babel_is_explicit(monkeypatch, tmp_path):
    path = tmp_path / "valid.js"
    path.write_text("export function f() {}\n", encoding="utf-8")
    monkeypatch.setattr(js_parser.subprocess, "run", lambda *args, **kwargs:
                        subprocess.CompletedProcess(args[0], 1, "", "Cannot find module babel_parser.cjs MODULE_NOT_FOUND"))
    report = parse_file_report(str(path))
    assert any(item["code"] == "js-backend-unavailable" for item in report["diagnostics"])
    assert report["parser"]["trust_level"] == "low"


def test_oversized_js_is_rejected_before_subprocess(monkeypatch, tmp_path):
    path = tmp_path / "large.js"
    path.write_bytes(b" " * (js_parser.MAX_FILE_BYTES + 1))
    def forbidden(*args, **kwargs):
        raise AssertionError("oversized input reached Node")
    monkeypatch.setattr(js_parser.subprocess, "run", forbidden)
    with pytest.raises(js_parser.JavaScriptParserError, match="byte limit"):
        js_parser.parse_report(str(path))
    report = parse_file_report(str(path))
    assert report["parser"]["confidence"] == 0.0
    assert report["diagnostics"][0]["code"] == "js-file-too-large"


def test_batch_failure_is_not_silently_dropped(tmp_path):
    path = tmp_path / "bad.js"
    path.write_text("function (\n", encoding="utf-8")
    with pytest.raises(js_parser.JavaScriptParserError):
        js_parser.parse_reports([str(path)])


def test_deep_ast_call_collection_does_not_truncate(tmp_path):
    path = tmp_path / "deep.js"
    path.write_text("function f() {\n" + "if (true) {\n" * 300 + "target();\n" + "}\n" * 300 + "}\n", encoding="utf-8")
    report = js_parser.parse_report(str(path))
    assert any(call["callee"] == "target" and call["line"] == 302 for call in report["calls"])


def test_batch_uses_one_subprocess(monkeypatch, tmp_path):
    first = tmp_path / "a.js"
    second = tmp_path / "b.js"
    first.write_text("a()", encoding="utf-8")
    second.write_text("b()", encoding="utf-8")
    calls = []
    def fake(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, '[{"defs":[],"calls":[]},{"defs":[],"calls":[]}]', "")
    monkeypatch.setattr(js_parser.subprocess, "run", fake)
    assert js_parser.parse_reports([str(first), str(second)]) == [{"defs": [], "calls": []}] * 2
    assert len(calls) == 1 and calls[0][0][-1] == "--batch"
    assert calls[0][1]["timeout"] <= js_parser.MAX_BATCH_TIMEOUT_SECONDS


def test_batch_resolves_relative_paths_before_switching_helper_cwd(monkeypatch, tmp_path):
    path = tmp_path / "relative.js"
    path.write_text("export function sample() {}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert js_parser.parse_reports(["relative.js"]) == [js_parser.parse_report("relative.js")]


def test_scan_batch_preserves_order_and_matches_single_reports(tmp_path):
    from scanner.parser_dispatch import parse_file_reports
    a = tmp_path / 'a.js'
    b = tmp_path / 'b.py'
    c = tmp_path / 'c.ts'
    a.write_text('export function a() {}\n', encoding='utf-8')
    b.write_text('def b(): pass\n', encoding='utf-8')
    c.write_text('export const c = () => a();\n', encoding='utf-8')
    paths = [str(a), str(b), str(c)]
    assert parse_file_reports(paths) == [parse_file_report(p) for p in paths]


def test_scan_batch_failure_preserves_valid_files_and_diagnostics(tmp_path):
    from scanner.parser_dispatch import parse_file_reports
    good = tmp_path / 'good.js'
    bad = tmp_path / 'bad.js'
    good.write_text('export function good() {}\n', encoding='utf-8')
    bad.write_text('function (\n', encoding='utf-8')
    reports = parse_file_reports([str(good), str(bad)])
    assert any(item['name'] == 'good' for item in reports[0]['defs'])
    assert reports[1]['diagnostics'] and reports[1]['parser']['confidence'] == 0.0
