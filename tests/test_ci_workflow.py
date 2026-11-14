"""Protect the CI dependency matrix and benchmark event boundary."""
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def _workflow():
    return yaml.load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_ci_exercises_supported_and_fallback_dependency_profiles():
    data = _workflow()
    assert {"push", "pull_request", "schedule", "workflow_dispatch"} <= set(data["on"])
    unit = data["jobs"]["unit"]
    matrix = unit["strategy"]["matrix"]
    assert {"3.11", "3.12", "3.13"} <= set(matrix["python-version"])
    assert {"full", "minimal"} == set(matrix["dependency-profile"])
    steps = unit["steps"]
    assert any("pytest -q" in step.get("run", "") and "'full'" in step.get("if", "") for step in steps)
    assert any("python -S tests/minimal_dependency_smoke.py" in step.get("run", "") and "'minimal'" in step.get("if", "") for step in steps)
    assert any("pytest -q -m integration" in step.get("run", "") for step in data["jobs"]["integration"]["steps"])


def test_benchmark_is_not_run_on_each_push_or_pull_request():
    benchmark = _workflow()["jobs"]["benchmark"]
    assert "schedule" in benchmark["if"] and "workflow_dispatch" in benchmark["if"]
    assert "push" not in benchmark["if"] and "pull_request" not in benchmark["if"]
    assert any("benchmarks/run.py" in step.get("run", "") for step in benchmark["steps"])


def test_ci_reports_scanner_line_and_branch_coverage():
    import tomllib
    unit = _workflow()["jobs"]["unit"]
    test_commands = [step.get("run", "") for step in unit["steps"]]
    assert any("--cov=scanner" in command and "--cov-branch" in command and "--cov-report=term-missing" in command for command in test_commands)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert any(dependency.startswith("pytest-cov") for dependency in project["project"]["optional-dependencies"]["dev"])
