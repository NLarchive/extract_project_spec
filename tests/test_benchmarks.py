"""Tests for benchmark result publication helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks import run as benchmark_run


class BenchmarkRunnerTests(unittest.TestCase):
    """Unit tests for benchmark markdown publication helpers."""

    def test_render_accuracy_markdown_includes_core_sections(self) -> None:
        """Verify the markdown renderer emits the aggregate and corpus tables."""
        results = {
            "status": "ok",
            "generated_at": "2026-05-14T12:00:00+00:00",
            "threshold_percent": 5.0,
            "repos": [
                {
                    "name": "psf/requests",
                    "sha": "v2.32.3",
                    "file_count": 131,
                    "parsers": {"python_parser": {"hits": 8}},
                }
            ],
            "parsers": {
                "python_parser": {
                    "precision": 0.0073,
                    "recall": 1.0,
                    "false_positives": 1494.0,
                    "hits": 11.0,
                    "misses": 0.0,
                }
            },
        }
        expectations = {
            "thresholds": {
                "default": {"precision_min": 0.0, "recall_min": 0.0},
                "python_parser": {"precision_min": 0.007, "recall_min": 1.0},
            }
        }

        text = benchmark_run._render_accuracy_markdown(results, expectations)

        self.assertIn("# Accuracy", text)
        self.assertIn("## Aggregate parser metrics", text)
        self.assertIn("| python_parser | 0.0073 | 1.0000 | 1494 | 11 | 0 |", text)
        self.assertIn("## Repository corpus", text)
        self.assertIn("psf/requests", text)

    def test_write_accuracy_report_persists_markdown_file(self) -> None:
        """Verify the accuracy writer creates the requested markdown file."""
        results = {
            "status": "ok",
            "generated_at": "2026-05-14T12:00:00+00:00",
            "threshold_percent": 5.0,
            "repos": [],
            "parsers": {},
        }

        with tempfile.TemporaryDirectory() as tempdir:
            output_path = Path(tempdir) / "ACCURACY.md"
            benchmark_run._write_accuracy_report(output_path, results, {})

            self.assertTrue(output_path.is_file())
            self.assertIn("# Accuracy", output_path.read_text(encoding="utf-8"))

    def test_score_repo_only_counts_curated_expectation_paths(self) -> None:
        """Verify uncurated files do not inflate false positives in benchmark scoring."""
        reports = [
            {
                "path": "src/a.py",
                "parser": {"module_name": "python_parser"},
                "defs": [
                    {"name": "foo", "type": "function"},
                    {"name": "bar", "type": "function"},
                ],
            },
            {
                "path": "src/noise.py",
                "parser": {"module_name": "python_parser"},
                "defs": [{"name": "noise", "type": "function"}],
            },
        ]
        expectations = {
            "demo/repo": {
                "files": [
                    {
                        "path": "src/a.py",
                        "expected_defs": ["foo"],
                    }
                ]
            }
        }

        score = benchmark_run._score_repo("demo/repo", reports, expectations)

        self.assertEqual(score["python_parser"]["hits"], 1)
        self.assertEqual(score["python_parser"]["misses"], 0)
        self.assertEqual(score["python_parser"]["false_positives"], 1)