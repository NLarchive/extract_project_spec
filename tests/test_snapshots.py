"""test_snapshots.py
====================
Regression snapshot tests using syrupy.

On the first run, syrupy writes the actual output to ``tests/__snapshots__/``.
Every subsequent run diffs against that snapshot — any silent change in
structure, ordering, or content fails the test immediately.

To update snapshots after an intentional change:
    pytest tests/test_snapshots.py --snapshot-update

Test groups
-----------
TestExtractorSnapshots     Folder listing, relations, and flow for
                           tests/fixtures/snapshot_project (root_only=True).
TestMainRepoSnapshots      Relations and flow sections for server.js and
                           task-database.js from the main repo.
"""

from __future__ import annotations

import os
from typing import List, Tuple, Dict, Any

import pytest
from syrupy.assertion import SnapshotAssertion

import app
import reporting.markdown_sections as markdown_sections
import scanner.registry as registry
import scanner.walker as walker

# ── Helpers ───────────────────────────────────────────────────────────────────


def _extractor_file_reports(extractor_root: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Build normalized file reports for the extractor project itself.

    @param extractor_root: Absolute path to the extractor project root fixture.
    @returns: Parsed file reports keyed by POSIX-style relative path.
    """
    gi = walker.GitignoreFilter(extractor_root, root_only=True)
    files = walker.walk_project(extractor_root, gi)
    return [(rel.replace("\\", "/"), app.parse_file_report(abs_)) for abs_, rel in files]


# ── TestExtractorSnapshots ────────────────────────────────────────────────────


class TestExtractorSnapshots:
    """Snapshot the output for a fixed fixture project, so adding a file to this repository never changes a snapshot."""

    def test_flat_listing_snapshot(self, snapshot_project, snapshot: SnapshotAssertion):
        """Snapshot the flat file listing for the extractor project.

        @param snapshot_project: Absolute path to the extractor project root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        gi = walker.GitignoreFilter(snapshot_project, root_only=True)
        listing = [p.replace("\\", "/") for p in walker._build_flat_listing(snapshot_project, gi)]
        assert listing == snapshot

    def test_relations_section_snapshot(self, snapshot_project, snapshot: SnapshotAssertion):
        """Snapshot the relations section rendered for the extractor project.

        @param snapshot_project: Absolute path to the extractor project root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        file_reports = _extractor_file_reports(snapshot_project)
        lines = markdown_sections.format_relations_section(file_reports)
        assert "\n".join(lines) == snapshot

    def test_flow_section_snapshot(self, snapshot_project, snapshot: SnapshotAssertion):
        """Snapshot the flow section rendered for the extractor project.

        @param snapshot_project: Absolute path to the extractor project root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        file_reports = _extractor_file_reports(snapshot_project)
        lines = markdown_sections.format_flow_section(file_reports)
        assert "\n".join(lines) == snapshot

    def test_app_py_defs_snapshot(self, snapshot_project, snapshot: SnapshotAssertion):
        """Snapshot the top-level non-structural symbols extracted from app.py.

        @param snapshot_project: Absolute path to the extractor project root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        app_py = os.path.join(snapshot_project, "app.py")
        report = app.parse_file_report(app_py)
        # Only snapshot names + types to keep the snapshot stable across
        # minor docstring or signature tweaks.
        summary = [
            {"name": d["name"], "type": d["type"]}
            for d in report["defs"]
            if d["type"] not in registry.structural_item_types()
        ]
        assert summary == snapshot


# ── TestMainRepoSnapshots ─────────────────────────────────────────────────────


class TestMainRepoSnapshots:
    """Snapshot relations and flow for key files in the main repo."""

    def test_server_js_relations_snapshot(self, repo_root, snapshot: SnapshotAssertion):
        """Snapshot normalized relation entries for the main repo server file.

        @param repo_root: Absolute path to the main repository root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        server_js = os.path.join(repo_root, "server.js")
        report = app.parse_file_report(server_js)
        # Snapshot sorted list so relation order doesn't cause spurious failures
        relations = sorted(
            [{"kind": r["kind"], "target": r["target"]} for r in report["relations"]],
            key=lambda x: (x["kind"], x["target"]),
        )
        assert relations == snapshot

    def test_server_js_flow_snapshot(self, repo_root, snapshot: SnapshotAssertion):
        """Snapshot normalized flow stages for the main repo server file.

        @param repo_root: Absolute path to the main repository root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        server_js = os.path.join(repo_root, "server.js")
        report = app.parse_file_report(server_js)
        # Snapshot stage names + sorted signals
        flow = [
            {"stage": f["stage"], "signals": sorted(f["signals"])}
            for f in report["flow"]
        ]
        assert flow == snapshot

    def test_task_database_js_defs_snapshot(self, repo_root, snapshot: SnapshotAssertion):
        """Snapshot exported function names from the main repo task database file.

        @param repo_root: Absolute path to the main repository root fixture.
        @param snapshot: Syrupy snapshot assertion fixture.
        """
        task_db = os.path.join(repo_root, "public", "scripts", "task-database.js")
        report = app.parse_file_report(task_db)
        names = sorted(
            d["name"] for d in report["defs"] if d["type"] == "function"
        )
        assert names == snapshot
