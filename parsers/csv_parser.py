"""
csv_parser.py
=============
Extracts column headers from the first data row of CSV, TSV, and similar
delimiter-separated value files.

Returns list of dicts: name, type, parent, signature, docstring, line
  type = 'csv-column'

Supported delimiters: comma (,), tab (\\t), semicolon (;), pipe (|)
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, List


# Sniff this many bytes to detect the delimiter
_SNIFF_BYTES = 8192

# Maximum columns to report (guard against malformed files with no delimiter)
_MAX_COLUMNS = 200


def _sniff_dialect(sample: str) -> "csv.Dialect":
    """Infer the delimiter dialect for a CSV-like sample string.

    @param sample: Initial text sample used to infer the delimiter style.
    @returns: Detected CSV dialect, or the default Excel dialect on failure.
    """
    try:
        return csv.Sniffer().sniff(sample, delimiters=",\t;|")
    except csv.Error:
        return csv.excel  # fall back to standard CSV


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a delimited text file and return entries for its columns.

    @param file_path: Absolute path to the CSV or TSV file to parse.
    @returns: Column entries, plus an optional leading comment entry when present.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace", newline="") as fh:
            raw = fh.read(_SNIFF_BYTES)
    except OSError:
        return []

    if not raw.strip():
        return []

    lines = raw.splitlines()
    if not lines:
        return []

    # If the first non-empty line looks like a comment, capture it as
    # a file-level description and skip it for header detection.
    comment_text: str = ""
    comment_line = 1
    header_line = 1
    while lines and (not lines[0].strip() or re.match(r"^\s*#", lines[0])):
        line = lines.pop(0)
        if line.strip():
            comment_text = line.lstrip().lstrip("#").strip()
            comment_line = header_line
        header_line += 1

    if not lines:
        return []

    # Infer from the header, so ragged data rows cannot hide its delimiter.
    dialect = _sniff_dialect(lines[0])

    # Parse the header row (first non-comment line)
    try:
        reader = csv.reader(io.StringIO(lines[0]), dialect=dialect)
        raw_headers = next(reader, [])
    except Exception:
        raw_headers = lines[0].split(",")

    headers = [h.strip().strip('"').strip("'") for h in raw_headers]
    headers = [h for h in headers if h][:_MAX_COLUMNS]

    if not headers:
        return []

    results: List[Dict[str, Any]] = []

    # Emit the comment as a file-level note if present
    if comment_text:
        results.append(
            {
                "name": comment_text,
                "type": "csv-comment",
                "parent": "",
                "signature": f"# {comment_text}",
                "docstring": "",
                "line": comment_line,
            }
        )

    for col_idx, col_name in enumerate(headers):
        results.append(
            {
                "name": col_name,
                "type": "csv-column",
                "parent": "",
                "signature": f"[col {col_idx + 1}] {col_name}",
                "docstring": "",
                "line": header_line,
            }
        )

    return results
