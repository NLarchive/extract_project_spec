"""Task graph validation catches broken references and stale lifecycle states."""

import json
from pathlib import Path

import jsonschema
import pytest

from scanner.task_validation import validate_task_graph
from reporting.markdown_sections import format_project_tasks_section


def test_current_task_graph_is_consistent():
    root = Path(__file__).resolve().parent.parent
    payload = json.loads((root / "node.tasks.json").read_text(encoding="utf-8"))
    schema = json.loads((root / "task-graph.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(payload, schema, format_checker=jsonschema.FormatChecker())
    assert validate_task_graph(payload, root) == []


def test_schema_rejects_invalid_priority():
    root = Path(__file__).resolve().parent.parent
    payload = json.loads((root / "node.tasks.json").read_text(encoding="utf-8"))
    schema = json.loads((root / "task-graph.schema.json").read_text(encoding="utf-8"))
    payload["tasks"][0]["priority"] = "Urgent-ish"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)


def test_validator_reports_bad_references_dates_and_state(tmp_path):
    payload = {
        "project": {"status": "Completed", "sprints": [], "milestones": [], "change_log": []},
        "categories": [], "workers": [], "required_fields": ["tasks[].status"],
        "tasks": [{"task_name": "example", "status": "In Progress", "category_name": "missing",
                   "start_date": "2026-01-02", "end_date": "2026-01-01", "due_date": "2026-01-03",
                   "dependencies": [{"predecessor_task_name": "absent"}], "related_paths": ["missing.py"]}],
    }
    warnings = validate_task_graph(payload, tmp_path)
    assert any("unknown category" in item for item in warnings)
    assert any("unknown dependency" in item for item in warnings)
    assert any("dates must" in item for item in warnings)
    assert any("missing related path" in item for item in warnings)
    assert any("unfinished tasks" in item for item in warnings)


def test_task_summary_surfaces_warnings(tmp_path):
    payload = {"project": {}, "tasks": [{"task_name": "broken"}], "required_fields": ["tasks[].status"]}
    (tmp_path / "node.tasks.json").write_text(json.dumps(payload), encoding="utf-8")
    assert any("[task-warning]" in line and "missing tasks[].status" in line
               for line in format_project_tasks_section(str(tmp_path)))


def test_component_task_graphs_reference_root_tasks():
    root = Path(__file__).resolve().parent.parent
    parent = json.loads((root / "node.tasks.json").read_text(encoding="utf-8"))
    schema = json.loads((root / "task-graph.schema.json").read_text(encoding="utf-8"))
    parent_tasks = {task["task_name"]: task for task in parent["tasks"]}
    for folder in ("analysis", "parsers", "scanner", "cli"):
        child = json.loads((root / folder / "node.tasks.json").read_text(encoding="utf-8"))
        jsonschema.validate(child, schema, format_checker=jsonschema.FormatChecker())
        assert child["parent_graph"] == "../node.tasks.json"
        for task in child["tasks"]:
            owner = parent_tasks[task["parent_task_name"]]
            assert task["status"] == owner["status"]
            assert task["progress_percentage"] == owner["progress_percentage"]
