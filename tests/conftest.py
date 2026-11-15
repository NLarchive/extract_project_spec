"""conftest.py
===========
Shared pytest fixtures for the map_project test suite.

Fixtures
--------
repo_root           Absolute path to the web-github-task-manager repo root.
extractor_root      Absolute path to tools/map_project/.
gi_repo             GitignoreFilter for the main repo (inherits parent rules).
gi_extractor        GitignoreFilter for the extractor project (root_only=True).
make_js_file        Factory: write an in-memory .js file in a temp dir.
make_py_file        Factory: write an in-memory .py file in a temp dir.
"""

from __future__ import annotations

import os
import sys
import tempfile
from typing import Callable

import pytest

# ── Canonical project paths ───────────────────────────────────────────────────

_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_EXTRACTOR_ROOT = os.path.dirname(_TEST_DIR)
_PARENT_DIR = os.path.dirname(_EXTRACTOR_ROOT)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)

from scanner.walker import GitignoreFilter, _find_git_root

# Git root for the sibling main repository when the wider workspace is available.
_REPO_ROOT = _find_git_root(_EXTRACTOR_ROOT) or os.path.dirname(
    os.path.dirname(_EXTRACTOR_ROOT)
)


@pytest.fixture(scope="session")
def repo_root() -> str:
    """Return the absolute path to the main repository root.

    @returns: Absolute path to the web-github-task-manager repository root.
    """
    if not os.path.isfile(os.path.join(_REPO_ROOT, "server.js")):
        pytest.skip("Main repository fixture is not present in this workspace")
    return _REPO_ROOT


@pytest.fixture(scope="session")
def snapshot_project() -> str:
    """Return the absolute path of the fixed project the extractor snapshots are taken from.

    @returns: Absolute path to tests/fixtures/snapshot_project; adding a file to this repository does not change it.
    """
    return os.path.join(_TEST_DIR, "fixtures", "snapshot_project")


@pytest.fixture(scope="session")
def extractor_root() -> str:
    """Return the absolute path to the extractor project root.

    @returns: Absolute path to the map_project repository root.
    """
    return _EXTRACTOR_ROOT


# ── GitignoreFilter fixtures ──────────────────────────────────────────────────


@pytest.fixture(scope="session")
def gi_repo(repo_root: str) -> GitignoreFilter:
    """Return a GitignoreFilter configured for the main repository.

    @param repo_root: Absolute path to the main repository root fixture.
    @returns: GitignoreFilter instance that inherits the main repo ignore rules.
    """
    return GitignoreFilter(repo_root)


@pytest.fixture(scope="session")
def gi_extractor(extractor_root: str) -> GitignoreFilter:
    """Return a GitignoreFilter scoped to the extractor project.

    @param extractor_root: Absolute path to the extractor project root fixture.
    @returns: GitignoreFilter instance limited to ignore files inside the extractor root.
    """
    return GitignoreFilter(extractor_root, root_only=True)


# ── Temp-file factories ───────────────────────────────────────────────────────


@pytest.fixture()
def tmp_dir(tmp_path):
    """Return a string alias for the per-test temporary directory.

    @param tmp_path: pytest temporary directory fixture.
    """
    return str(tmp_path)


@pytest.fixture()
def make_js_file(tmp_path) -> Callable[[str, str], str]:
    """Return a factory that writes a JavaScript file inside the temp directory.

    @param tmp_path: pytest temporary directory fixture.
    @returns: Callable that writes ``<name>.js`` and returns its absolute path.
    """

    def _factory(name: str, content: str) -> str:
        path = str(tmp_path / f"{name}.js")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    return _factory


@pytest.fixture()
def make_py_file(tmp_path) -> Callable[[str, str], str]:
    """Return a factory that writes a Python file inside the temp directory.

    @param tmp_path: pytest temporary directory fixture.
    @returns: Callable that writes ``<name>.py`` and returns its absolute path.
    """

    def _factory(name: str, content: str) -> str:
        path = str(tmp_path / f"{name}.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    return _factory
