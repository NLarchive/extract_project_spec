"""Test support shared by every context tool: pytest fixtures over core.sample (a git project `sample`, a plain `folder`, a task graph) and contract validation.

Used only from tests: a tool's tests/conftest.py does `from core.testing import *`. Needs pytest; never imported at runtime."""
import os
from pathlib import Path

import pytest

from support.sample import *  # noqa: F401,F403  (names the tests import from conftest)
from support.sample import Repo, SAMPLE, TASKS_DOC, make_sample, write_tree, write_lf  # noqa: F401


@pytest.fixture(autouse=True)
def isolated_git_env(monkeypatch, tmp_path):
    """Keep user/system git config from leaking into tests."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path / "proj")


@pytest.fixture
def history(repo: Repo) -> Repo:
    """Two commits exercising modify, insert, rename, delete, ignored, sensitive, binary, secret."""
    repo.write("src/app.py", numbered(10))
    repo.write("old_name.py", "old\n")
    repo.write("gone.txt", "bye\n")
    repo.write("package-lock.json", '{"a": 1}\n')
    repo.commit("initial")
    repo.write("src/app.py", numbered(10).replace("line 5\n", "line FIVE\n").replace("line 7\n", "line 7\nnew after 7\n"))
    repo.git("mv", "old_name.py", "new_name.py")
    repo.git("rm", "-q", "gone.txt")
    repo.write("package-lock.json", '{"a": 2}\n')
    repo.write("config.py", 'KEY = "AKIAABCDEFGHIJKLMNOP"\npassword = "hunter2hunter2"\n')
    repo.write(".env", "SECRET=abc\n")
    repo.write("img.bin", b"a\0b\0c")
    repo.commit("second change\n\nbody text token=ghp_abcdefghijklmnopqrstuvwxyz0123456789ab")
    return repo


@pytest.fixture
def sample(repo: Repo) -> Repo:
    """Git project with two commits; the second one changes calc.add."""
    return make_sample(repo)


@pytest.fixture
def folder(tmp_path) -> Path:
    """The same project as a plain folder (no git)."""
    root = tmp_path / "plain"
    root.mkdir()
    write_tree(root, SAMPLE)
    return root


@pytest.fixture
def tasks_file(tmp_path) -> Path:
    import copy
    import json
    path = tmp_path / "graph" / "node.tasks.json"
    path.parent.mkdir()
    path.write_text(json.dumps(copy.deepcopy(TASKS_DOC), indent=2), encoding="utf-8")
    return path


def validate_contract(doc, name):
    import jsonschema
    schema = load_schema(name)
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(doc)


def load_schema(name):
    """Contract `name` as declared in this unit's own schema.json ("contracts" section)."""
    import json
    doc = json.loads((Path(__file__).resolve().parents[2] / "schema.json").read_text(encoding="utf-8"))
    return doc["contracts"][name]
