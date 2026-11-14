"""Bounded adversarial smoke tests for regex-backed source parsers."""
from pathlib import Path
import subprocess
import sys

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("module, extension", [
    ("java_parser", ".java"), ("kotlin_parser", ".kt"), ("php_parser", ".php"),
    ("sql_parser", ".sql"), ("css_parser", ".scss"), ("md_parser", ".md"), ("csv_parser", ".csv"),
])
@given(size=st.integers(min_value=1000, max_value=8000),
       character=st.sampled_from([" ", "(", "{", "'", "a"]))
@settings(max_examples=6, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_adversarial_input_finishes_within_budget(tmp_path, module, extension, size, character):
    path = tmp_path / ("input" + extension)
    path.write_text((character * size) + "\n" + ("/*" * 100) + "\n", encoding="utf-8")
    script = (
        "import importlib,sys; m=importlib.import_module('parsers.'+sys.argv[1]); "
        "setattr(m,'_TS_PHP_PARSER',None); setattr(m,'_TS_CSS_PARSER',None); m.parse(sys.argv[2])"
    )
    result = subprocess.run([sys.executable, "-c", script, module, str(path)], cwd=ROOT,
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
