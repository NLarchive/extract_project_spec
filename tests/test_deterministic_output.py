"""Reproducibility of generated reports and command headers."""
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def _run(*args):
    subprocess.run([sys.executable, str(ROOT / "app.py"), *map(str, args)],
                   cwd=ROOT, check=True, capture_output=True)


def test_repeated_scan_excludes_generated_outputs_and_has_portable_header(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "sample.py").write_text('"""Example."""\n\ndef hello():\n    return 1\n', encoding="utf-8")
    output = project / "report.md"
    html = project / "report.html"
    graph = project / "graph.json"
    openapi = project / "openapi.json"
    structure = project / "structure.json"
    exposure = project / "exposure.json"
    args = ("--root", project, "--output", output, "--output-html", html,
            "--graph-json", graph, "--openapi", openapi, "--structure-json", structure,
            "--exposure-json", exposure, "--no-timestamp")
    paths = (output, html, graph, openapi, structure, exposure)
    _run(*args)
    first = [path.read_bytes() for path in paths]
    _run(*args)
    second = [path.read_bytes() for path in paths]
    assert first == second
    assert all(b"\r" not in blob for blob in first)
    assert b"Generated:" not in first[0] and b"Generated:" not in first[1]
    header = first[0].decode("utf-8").splitlines()[1]
    assert str(ROOT / "app.py") in header
    assert str(project) in header and str(output) in header
    assert b"report.html" not in first[0].split(b"<!--", 1)[-1].split(b"-->", 1)[-1]


def test_crlf_option_and_default_timestamp(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "sample.py").write_text("def hello():\n    pass\n", encoding="utf-8")
    output = tmp_path / "report.md"
    _run("--root", project, "--output", output, "--line-endings", "crlf")
    result = output.read_bytes()
    assert b"\r\n" in result and b"\n" not in result.replace(b"\r\n", b"")
    assert b"Generated:" in result


def test_embedded_mixed_newlines_follow_requested_style(tmp_path, monkeypatch):
    from cli.runner import run_cli
    project = tmp_path / "project"
    project.mkdir()
    (project / "sample.py").write_text("def hello():\n    pass\n", encoding="utf-8")
    output = tmp_path / "report.md"
    monkeypatch.setattr("cli.runner.markdown_sections.format_file_section", lambda *args, **kwargs: ["first\r\nsecond\rthird"])
    run_cli(["--root", str(project), "--output", str(output), "--line-endings", "crlf", "--no-timestamp"])
    result = output.read_bytes()
    assert b"first\r\nsecond\r\nthird" in result
    assert b"\r\r\n" not in result
    assert b"\n" not in result.replace(b"\r\n", b"")


def test_header_command_runs_from_another_directory(tmp_path):
    project = tmp_path / "project with spaces"
    project.mkdir()
    (project / "sample.py").write_text("def hello(): pass\n", encoding="utf-8")
    output = project / "report.md"
    _run("--root", project, "--output", output, "--no-timestamp")
    command = output.read_text(encoding="utf-8").split("run: ", 1)[1].split(" -->", 1)[0]
    assert command.startswith("python "), command
    command = f'"{sys.executable}" ' + command[len("python "):]  # the interpreter running the tests, not whichever `python` is first on PATH
    result = subprocess.run(command, cwd=tmp_path, shell=True, capture_output=True)
    assert result.returncode == 0, result.stderr


def test_cli_batches_only_files_that_survive_filters(tmp_path, monkeypatch):
    from cli import runner
    from scanner.report_contracts import empty_file_report
    project = tmp_path / "project"
    project.mkdir()
    (project / "sample.js").write_text("function hello() {}\n", encoding="utf-8")
    (project / "tests").mkdir()
    (project / "tests" / "excluded.js").write_text("function test() {}\n", encoding="utf-8")
    (project / "data").mkdir()
    (project / "data" / "excluded.json").write_text("{}", encoding="utf-8")
    output = project / "report.md"
    output.write_text("previous output", encoding="utf-8")
    calls = []
    def batch(paths):
        calls.append(paths)
        return [empty_file_report() for _ in paths]
    monkeypatch.setattr(runner._dispatch, "parse_file_reports", batch)
    runner.run_cli(["--root", str(project), "--output", str(output), "--exclude-tests", "--exclude-data", "--no-timestamp"])
    assert len(calls) == 1 and [Path(path).name for path in calls[0]] == ["sample.js"]
