"""GitHub Actions trigger keys must survive YAML boolean resolution."""

import yaml

from parsers.yaml_parser import parse


def test_workflow_triggers_are_not_coerced_to_boolean(tmp_path):
    path = tmp_path / "workflow.yml"
    path.write_text("on:\n  push:\n  pull_request:\nactive: true\n", encoding="utf-8")
    items = parse(str(path))
    assert any(item["name"] == "on" and item["type"] == "yaml-key" for item in items)
    assert any(item["type"] == "yaml-on" and "push" in item["signature"] for item in items)
    assert any(item["name"] == "active" and item["signature"] == "active: True" for item in items)
    assert yaml.safe_load("on: true") == {True: True}
