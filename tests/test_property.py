"""test_property.py
==================
Property-based tests using Hypothesis.

These tests generate hundreds of random file contents and verify that the
extractor: (a) never raises an unhandled exception, (b) always returns
output that conforms to the expected data shapes, and (c) obeys invariants
that must hold regardless of input.

Test groups
-----------
TestParseFileReportInvariants   Invariants over parse_file_report() output for
                                arbitrary JS/Python content.
TestGitignoreFilterInvariants   Invariants over GitignoreFilter behaviour for
                                arbitrary pattern strings.
TestFormatSectionInvariants     Invariants over _format_file_section output for
                                arbitrary report dicts.
"""

from __future__ import annotations

import os
import string

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import app
import reporting.markdown_sections as markdown_sections
import scanner.walker as walker

# ── Shared strategies ─────────────────────────────────────────────────────────

# Printable ASCII text (code-like but safe for file writes)
_text = st.text(
    alphabet=string.printable,
    min_size=0,
    max_size=2000,
)

# Arbitrary identifier-like strings
_identifier = st.text(
    alphabet=string.ascii_letters + string.digits + "_",
    min_size=1,
    max_size=40,
)

# Valid def types that carry docstrings
_CODE_DEF_TYPES = ["function", "class", "method", "constant"]

_def_entry = st.fixed_dictionaries(
    {
        "name": _identifier,
        "type": st.sampled_from(_CODE_DEF_TYPES),
        "parent": st.one_of(st.just(""), _identifier),
        "signature": _text.map(lambda s: s[:80]),
        "docstring": _text.map(lambda s: s[:120]),
        "line": st.integers(min_value=0, max_value=9999),
    }
)

_report_dict = st.fixed_dictionaries(
    {
        "defs": st.lists(_def_entry, max_size=20),
        "file_summary": _text.map(lambda s: s[:200]),
        "relations": st.lists(
            st.fixed_dictionaries(
                {
                    "kind": st.sampled_from(["import", "import-from", "require", "asset"]),
                    "target": st.text(min_size=1, max_size=60).filter(lambda s: s.strip()),
                }
            ),
            max_size=15,
        ),
        "flow": st.lists(
            st.fixed_dictionaries(
                {
                    "stage": st.sampled_from(["input", "transform", "state", "output"]),
                    "signals": st.lists(_identifier, min_size=1, max_size=4),
                }
            ),
            max_size=4,
        ),
    }
)


# ── TestParseFileReportInvariants ─────────────────────────────────────────────


class TestParseFileReportInvariants:
    """parse_file_report must never raise and must always return valid shapes."""

    @given(content=_text)
    @settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_js_file_never_raises(self, tmp_path, content):
        """Verify arbitrary JavaScript content never crashes parse_file_report.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary JavaScript-like text written to the temp file.
        """
        path = str(tmp_path / "arb.js")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        # Must not raise
        report = app.parse_file_report(path)
        assert isinstance(report, dict)
        assert "defs" in report
        assert "relations" in report
        assert "flow" in report
        assert "file_summary" in report

    @given(content=_text)
    @settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_py_file_never_raises(self, tmp_path, content):
        """Verify arbitrary Python content never crashes parse_file_report.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary Python-like text written to the temp file.
        """
        path = str(tmp_path / "arb.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        report = app.parse_file_report(path)
        assert isinstance(report["defs"], list)
        assert isinstance(report["relations"], list)
        assert isinstance(report["flow"], list)
        assert isinstance(report["file_summary"], str)

    @given(content=_text)
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_css_file_never_raises(self, tmp_path, content):
        """Verify arbitrary CSS content never crashes parse_file_report.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary CSS-like text written to the temp file.
        """
        path = str(tmp_path / "arb.css")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        report = app.parse_file_report(path)
        assert isinstance(report, dict)

    @given(content=_text)
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_html_file_never_raises(self, tmp_path, content):
        """Verify arbitrary HTML content never crashes parse_file_report.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary HTML-like text written to the temp file.
        """
        path = str(tmp_path / "arb.html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        report = app.parse_file_report(path)
        assert isinstance(report, dict)

    @given(content=_text)
    @settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_json_file_never_raises(self, tmp_path, content):
        """Verify arbitrary JSON content never crashes parse_file_report.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary JSON-like text written to the temp file.
        """
        path = str(tmp_path / "arb.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        report = app.parse_file_report(path)
        assert isinstance(report, dict)

    @given(content=_text)
    @settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_relations_targets_are_never_blank(self, tmp_path, content):
        """Verify every produced relation has a non-blank target string.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary JavaScript-like text written to the temp file.
        """
        path = str(tmp_path / "arb.js")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        report = app.parse_file_report(path)
        for rel in report["relations"]:
            assert rel.get("target", "").strip(), f"Blank target in relation: {rel}"

    @given(content=_text)
    @settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_flow_stages_are_always_valid(self, tmp_path, content):
        """Verify every inferred flow item uses a known stage name.

        @param tmp_path: pytest temporary directory fixture.
        @param content: Arbitrary Python-like text written to the temp file.
        """
        valid_stages = {"input", "transform", "state", "output"}
        path = str(tmp_path / "arb.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        report = app.parse_file_report(path)
        for item in report["flow"]:
            assert item["stage"] in valid_stages, f"Unknown stage: {item['stage']!r}"


# ── TestGitignoreFilterInvariants ─────────────────────────────────────────────


class TestGitignoreFilterInvariants:
    """GitignoreFilter must never raise and must return bool from is_ignored."""

    @given(
        patterns=st.lists(
            st.text(alphabet=string.printable.replace("\n", ""), max_size=40),
            max_size=20,
        )
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_is_ignored_always_returns_bool(self, tmp_path, patterns):
        """Verify GitignoreFilter.is_ignored always returns a boolean value.

        @param tmp_path: pytest temporary directory fixture.
        @param patterns: Arbitrary ignore-pattern lines written into ``.gitignore``.
        """
        gi_path = str(tmp_path / ".gitignore")
        with open(gi_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(patterns))
        gi = walker.GitignoreFilter(str(tmp_path), root_only=True)
        target = str(tmp_path / "some_file.js")
        open(target, "w").close()
        result = gi.is_ignored(target)
        assert isinstance(result, bool)


# ── TestFormatSectionInvariants ───────────────────────────────────────────────


class TestFormatSectionInvariants:
    """format_*_section functions must never raise and must return list[str]."""

    @given(report=_report_dict, rel_path=_identifier)
    @settings(max_examples=150, deadline=None)
    def test_format_file_section_never_raises(self, report, rel_path):
        """Verify file-section formatting accepts arbitrary valid report dicts.

        @param report: Synthetic report dict generated by Hypothesis.
        @param rel_path: Arbitrary identifier used as the synthetic file stem.
        """
        lines = markdown_sections.format_file_section(rel_path + ".js", report)
        assert isinstance(lines, list)
        assert all(isinstance(ln, str) for ln in lines)

    @given(report=_report_dict, rel_path=_identifier)
    @settings(max_examples=150, deadline=None)
    def test_format_file_section_ends_with_blank_line(self, report, rel_path):
        """Verify every formatted file section ends with a blank separator line.

        @param report: Synthetic report dict generated by Hypothesis.
        @param rel_path: Arbitrary identifier used as the synthetic file stem.
        """
        lines = markdown_sections.format_file_section(rel_path + ".js", report)
        # Section always ends with an empty string (blank separator line)
        assert lines[-1] == "", f"Last line was {lines[-1]!r}, expected empty string"

    @given(
        file_reports=st.lists(
            st.tuples(
                _identifier,
                _report_dict,
            ),
            max_size=10,
        )
    )
    @settings(max_examples=100)
    def test_format_relations_section_never_raises(self, file_reports):
        """Verify relations-section formatting accepts arbitrary tagged file reports.

        @param file_reports: Synthetic file-report tuples generated by Hypothesis.
        """
        # Add .js suffix so rel_path looks like a file path
        tagged = [(name + ".js", report) for name, report in file_reports]
        result = markdown_sections.format_relations_section(tagged)
        assert isinstance(result, list)
        assert all(isinstance(ln, str) for ln in result)

    @given(
        file_reports=st.lists(
            st.tuples(
                _identifier,
                _report_dict,
            ),
            max_size=10,
        )
    )
    @settings(max_examples=100)
    def test_format_flow_section_never_raises(self, file_reports):
        """Verify flow-section formatting accepts arbitrary tagged file reports.

        @param file_reports: Synthetic file-report tuples generated by Hypothesis.
        """
        tagged = [(name + ".js", report) for name, report in file_reports]
        result = markdown_sections.format_flow_section(tagged)
        assert isinstance(result, list)
        assert all(isinstance(ln, str) for ln in result)
