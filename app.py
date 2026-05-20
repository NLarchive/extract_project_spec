"""Minimal compatibility facade.

The canonical implementation now lives under scanner/, reporting/, cli/, and
analysis/. This module intentionally keeps a small surface for backwards
compatibility and CLI script entry.
"""

from __future__ import annotations

from scanner.walker import GitignoreFilter as _GitignoreFilterBase
from scanner.parser_dispatch import parse_file_report as _parse_file_report_impl
from scanner.report_contracts import FileReport

__all__ = [
    "GitignoreFilter",
    "parse_file_report",
    "main",
]


class GitignoreFilter(_GitignoreFilterBase):
    """Compatibility alias to scanner.walker.GitignoreFilter."""


def parse_file_report(abs_path: str) -> FileReport:
    """Parse one file and return the normalized report plus derived metadata."""
    return _parse_file_report_impl(abs_path)


def main() -> None:
    """CLI entrypoint delegated to cli.runner."""
    from cli.runner import run_cli  # noqa: PLC0415

    run_cli()


if __name__ == "__main__":
    main()
