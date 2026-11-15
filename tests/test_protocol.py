"""Protocol conformance + {input, expected_output} cases of one unit.  COPIED into each unit as tests/test_protocol.py.

tests/unit.json: [{"name", "tool", "args", "files"?, "before"?: [{"tool", "args"}], "expect": {"/json/pointer": value | {"exists": true}}, "valid"?: contract name}]
"before" are calls made first, in order, in the same scratch environment, for a tool that needs earlier state (a workspace that must exist before edits are applied)
placeholders in args: "$FOLDER" (plain folder with `files`, default sample), "$REPO" (git sample project), "$TMP" (scratch dir), {"$file": "fixtures/x.json"}"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from support.sample import Repo, SAMPLE, make_sample, write_tree
from support.testing import validate_contract

UNIT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((UNIT / "schema.json").read_text(encoding="utf-8"))
CASES = json.loads((UNIT / "tests" / "unit.json").read_text(encoding="utf-8")) if (UNIT / "tests" / "unit.json").exists() else []


def _ops():
    sys.path.insert(0, str(UNIT))
    from lib.ops import OPS
    return OPS


def _env(tmp_path, case):
    folder = tmp_path / "folder"
    folder.mkdir()
    write_tree(folder, case.get("files") or SAMPLE)
    repo = make_sample(Repo(tmp_path / "repo"))
    return {"$FOLDER": str(folder), "$REPO": str(repo.path), "$TMP": str(tmp_path)}


def _subst(value, env):
    if isinstance(value, str):
        for k, v in env.items():
            value = value.replace(k, v)
        return value
    if isinstance(value, list):
        return [_subst(v, env) for v in value]
    if isinstance(value, dict):
        if set(value) == {"$file"}:
            return json.loads((UNIT / "tests" / value["$file"]).read_text(encoding="utf-8"))
        return {k: _subst(v, env) for k, v in value.items()}
    return value


def _pointer(doc, ptr):
    cur = doc
    for part in [p for p in ptr.split("/") if p]:
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def test_every_tool_is_declared_and_implemented():
    ops = _ops()
    declared = {t["name"] for t in SCHEMA["tools"]}
    assert declared == set(ops), (declared ^ set(ops))
    for t in SCHEMA["tools"]:
        assert t["name"].startswith(SCHEMA["name"] + "__") and len(t["name"]) <= 64
        assert t["inputSchema"]["type"] == "object" and t["description"]


def test_every_tool_is_fully_defined():
    """What a caller (or an MCP client) sees must be enough to call the tool: every input says what it means, the output says what it holds, a case shows a call."""
    covered = {c["tool"] for c in CASES}
    gaps = []
    for t in SCHEMA["tools"]:
        props = t["inputSchema"].get("properties", {})
        gaps += [f"{t['name']}.{k}: no description" for k, v in props.items() if not (v.get("description") or "").strip() and "x-contract" not in v]
        gaps += [f"{t['name']}: required {k} is not an input" for k in t["inputSchema"].get("required", []) if k not in props]
        if len(t["description"]) < 25:
            gaps.append(f"{t['name']}: description too short")
        if t["inputSchema"].get("additionalProperties") is not False:
            gaps.append(f"{t['name']}: unknown inputs are not refused (additionalProperties)")
        out = t.get("outputSchema") or {}
        if not out.get("properties") or not out.get("required"):
            gaps.append(f"{t['name']}: outputSchema must list its properties and which are required")
        if t["name"] not in covered:
            gaps.append(f"{t['name']}: no case in tests/unit.json")
    assert not gaps, gaps


def _front(text):
    lines = text.splitlines()
    assert lines and lines[0] == "---", "SKILL.md must start with its frontmatter on the first line"
    end = lines.index("---", 1)
    fields = {}
    for line in lines[1:end]:
        if ": " in line and not line.startswith(" "):
            key, value = line.split(": ", 1)
            fields[key] = json.loads(value) if value.startswith('"') else value
    return fields, lines[end + 1:]


def test_skill_is_a_valid_skill_that_documents_every_tool():
    """SKILL.md is what an agent loads when it uses the unit: a name, a description that says when to use it, how to call the tools, and a pointer to the detail."""
    fields, body = _front((UNIT / "SKILL.md").read_text(encoding="utf-8"))
    name = fields["name"]
    assert len(name) <= 64 and all(c.isalnum() and c.islower() or c.isdigit() or c == "-" for c in name) and "--" not in name and not name.startswith("-") and not name.endswith("-"), name
    assert SCHEMA["name"].replace("_", "-") in name
    description = fields["description"]
    assert description and len(description) <= 1024 and "<" not in description and ">" not in description
    assert "Use when" in description, "the description must say when to use the unit"
    assert len(fields.get("compatibility", "")) <= 500
    assert len(body) < 500, "keep SKILL.md short; the detail belongs in reference.md"
    text = "\n".join(body)
    assert "reference.md" in text and "## Call a tool" in text and "Through MCP" in text
    reference = (UNIT / "reference.md").read_text(encoding="utf-8")
    for t in SCHEMA["tools"]:
        assert f"`{t['name']}`" in text, f"SKILL.md does not list {t['name']}"
        assert f"### `{t['name']}`" in reference, f"reference.md does not describe {t['name']}"


def test_describe_and_mcp_handshake():
    main = str(UNIT / "main.py")
    out = json.loads(subprocess.run([sys.executable, main, "describe"], capture_output=True, check=True, cwd=UNIT).stdout)
    assert [t["name"] for t in out["tools"]] == [t["name"] for t in SCHEMA["tools"]]
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nope", "arguments": {}}}]
    proc = subprocess.run([sys.executable, main, "serve"], input="\n".join(map(json.dumps, msgs)) + "\n", capture_output=True, text=True, cwd=UNIT)
    replies = [json.loads(l) for l in proc.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]
    assert replies[0]["result"]["serverInfo"]["name"] == SCHEMA["name"]
    assert len(replies[1]["result"]["tools"]) == len(SCHEMA["tools"])
    assert "error" in replies[2]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_unit_case(case, tmp_path):
    from lib._prims.shell import call
    env = _env(tmp_path, case)
    for step in case.get("before", []):
        call(_ops(), step["tool"], _subst(step["args"], env))
    result = call(_ops(), case["tool"], _subst(case["args"], env))
    if case.get("valid"):
        validate_contract(result, case["valid"])
    for ptr, want in case.get("expect", {}).items():
        got = _pointer(result, ptr)
        if isinstance(want, dict) and "exists" in want:
            continue
        assert got == want, (ptr, got, want)


def test_run_command_matches_call(tmp_path):
    """`run` on the command line gives the same document as calling the operation."""
    cases = [c for c in CASES if c.get("repeatable", True) and not c.get("before")]
    if not cases:
        pytest.skip("no repeatable case")
    case = cases[0]
    env = _env(tmp_path, case)
    args = _subst(case["args"], env)
    proc = subprocess.run([sys.executable, str(UNIT / "main.py"), "run", case["tool"], "--args", json.dumps(args)], capture_output=True, text=True, cwd=UNIT)
    assert proc.returncode == 0, proc.stderr
    from lib._prims.shell import call
    assert json.loads(proc.stdout) == json.loads(json.dumps(call(_ops(), case["tool"], args)))


def test_version_is_single_sourced():
    import lib
    manifest = json.loads((UNIT / "manifest.json").read_text(encoding="utf-8"))
    assert lib.__version__ == manifest["version"] == SCHEMA["version"]


def test_reference_describes_the_current_schema():
    """reference.md is generated from schema.json. A stale one tells an agent about inputs that are gone or hides new ones, so the unit's own suite refuses it."""
    reference = (UNIT / "reference.md").read_text(encoding="utf-8")
    for t in SCHEMA["tools"]:
        section = reference.split(f"### `{t['name']}`", 1)
        assert len(section) == 2, f"reference.md has no section for {t['name']}"
        body = section[1].split("\n### `", 1)[0]
        listed = set(re.findall(r"^\| `([A-Za-z0-9_]+)` \|", body, re.M))
        declared = set(t["inputSchema"].get("properties", {}))
        assert listed == declared, f"reference.md is stale for {t['name']}: inputs {sorted(listed ^ declared)} differ from schema.json; run `python -m orchestrator skills`"
        for name in t["inputSchema"].get("required", []):
            assert re.search(rf"^\| `{name}` \|[^\n]*\| yes \|", body, re.M), f"reference.md does not mark {name} of {t['name']} as required"
