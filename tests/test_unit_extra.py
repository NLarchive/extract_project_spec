"""Checks specific to map_project beyond the shared protocol conformance in test_protocol.py."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

UNIT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((UNIT / "schema.json").read_text(encoding="utf-8"))
SAMPLE = {
    "calc.py": 'def add(a, b):\n    """Return the sum."""\n    return a + b\n',
    "web/util.js": "export function greet(name) { return 'hi ' + name; }\n",
}


def _ops():
    sys.path.insert(0, str(UNIT))
    from lib.ops import OPS
    return OPS


def _folder(tmp_path):
    folder = tmp_path / "folder"
    for rel, text in SAMPLE.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return str(folder)


def test_a_bad_limit_is_a_tool_error_not_a_crash(tmp_path):
    from lib._prims.shell import call
    ops = _ops()
    folder = _folder(tmp_path)
    assert call(ops, "map_project__parse_file", {"path": str(Path(folder) / "calc.py")})["confidence"] > 0
    with pytest.raises(Exception) as err:
        call(ops, "map_project__scan", {"root": folder, "max_files": 0})
    assert "max_files" in str(err.value)


def test_output_matches_the_published_graph_contract(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    from lib._prims.shell import call
    graph = call(_ops(), "map_project__graph", {"root": _folder(tmp_path)})
    jsonschema.validate(graph, SCHEMA["contracts"]["project-graph"])


def test_contract_copy_equals_the_checked_in_graph_schema():
    assert SCHEMA["contracts"]["project-graph"] == json.loads((UNIT / "graph.schema.json").read_text(encoding="utf-8"))
