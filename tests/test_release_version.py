"""Release version and tag consistency checks."""
from pathlib import Path
import json
import tomllib

import pytest
import yaml

import api_server
from analysis.semantic_graph import SemanticGraph, build_openapi_31
from scanner.version import VERSION, require_release_tag

ROOT = Path(__file__).resolve().parents[1]


def test_package_and_api_versions_derive_from_one_constant():
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in package["project"] and "version" in package["project"]["dynamic"]
    assert package["tool"]["setuptools"]["dynamic"]["version"]["attr"] == "scanner.version.VERSION"
    manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    assert manifest["version"] == lock["version"] == lock["packages"][""]["version"] == VERSION
    assert api_server.SERVICE_VERSION == VERSION
    assert api_server.build_service_openapi()["info"]["version"] == VERSION
    assert build_openapi_31(SemanticGraph())["info"]["version"] == VERSION


def test_release_tags_must_match_version():
    require_release_tag(f"v{VERSION}")
    with pytest.raises(ValueError, match="does not match"):
        require_release_tag("v999.0.0")
    with pytest.raises(ValueError, match="does not match"):
        require_release_tag(VERSION)


def test_release_workflow_checks_tag_and_changelog_is_seeded():
    workflow = yaml.load((ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["build"]["steps"]
    gate = next(step for step in steps if step.get("name") == "Verify release tag matches package version")
    assert "refs/tags/" in gate["if"] and "require_release_tag" in gate["run"]
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8-sig")
    assert "## [Unreleased]" in changelog and "### Added" in changelog and "node.tasks.json" in changelog
    assert "include CHANGELOG.md" in (ROOT / "MANIFEST.in").read_text(encoding="utf-8-sig")
