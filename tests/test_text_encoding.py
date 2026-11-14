"""Source and docs must not carry double-encoded UTF-8 (mojibake): it ends up in generated reports and help text."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = ("analysis", "cli", "docstring", "examples", "parsers", "reporting", "scanner", "tests")
SKIP_PARTS = {"vendor", "fixtures", "__pycache__", "__snapshots__"}
SUFFIXES = {".py", ".md", ".yaml", ".yml", ".mjs"}
# the first bytes of a UTF-8 character read back as Latin-1/CP1252, written with escapes so this file stays clean
BAD = ("Â«", "Â»", "Â·", "â€", "â\u0094")


def _files():
    for name in ("README.md", "app.py", "api_server.py", "CHANGELOG.md"):
        if (ROOT / name).exists():
            yield ROOT / name
    for folder in SCAN_DIRS:
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in SUFFIXES and not SKIP_PARTS & set(path.parts) and path.name != Path(__file__).name:
                yield path


def test_no_double_encoded_text():
    found = []
    for path in _files():
        text = path.read_text(encoding="utf-8")
        found += [f"{path.relative_to(ROOT)}: {bad.encode('unicode_escape').decode()}" for bad in BAD if bad in text]
    assert not found, found
