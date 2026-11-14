"""Exercise deliberately degraded parser paths without third-party packages.

Run with ``python -S tests/minimal_dependency_smoke.py``. This is a fallback
smoke test, not a supported installation: normal installs require PyYAML and
Tree-sitter as declared by the project metadata.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class MinimalDependencySmoke(unittest.TestCase):
    def test_site_dependencies_are_absent(self):
        for module in ("yaml", "tree_sitter", "tree_sitter_languages"):
            self.assertIsNone(importlib.util.find_spec(module), module)

    def test_python_parser_works_without_site_packages(self):
        from scanner.parser_dispatch import parse_file_report

        report = parse_file_report(str(ROOT / "tests/fixtures/graph_contract/example.py"))
        self.assertTrue(any(item["name"] == "decorated" for item in report["defs"]))
        self.assertEqual(report["parser"]["module_name"], "python_parser")

    def test_yaml_fallback_warns_and_retains_top_level_keys(self):
        from scanner.parser_dispatch import parse_file_report

        report = parse_file_report(str(ROOT / ".github/workflows/ci.yml"))
        self.assertEqual(report["parser"]["parser_mode"], "regex-fallback")
        self.assertTrue(any(item["name"] == "jobs" for item in report["defs"]))
        self.assertTrue(any(item["code"] == "yaml-regex-fallback" for item in report["diagnostics"]))

    def test_php_and_css_fallbacks_are_reported(self):
        from scanner.parser_dispatch import parse_file_report

        for relative, code in (
            ("benchmarks/fixtures/css_php_sql/src/example.php", "php-tree-sitter-fallback"),
            ("benchmarks/fixtures/css_php_sql/styles/theme.css", "css-tree-sitter-fallback"),
        ):
            with self.subTest(path=relative):
                report = parse_file_report(str(ROOT / relative))
                self.assertTrue(report["defs"])
                self.assertTrue(any(item["code"] == code for item in report["diagnostics"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
