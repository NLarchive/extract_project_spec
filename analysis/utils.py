"""Shared utility helpers for project analysis modules."""

from __future__ import annotations

from pathlib import Path


def read_text(abs_path: str) -> str:
    """Read a source file as UTF-8 text with replacement semantics.

    @param abs_path: Absolute path to the file to read.
    @returns: File contents, or an empty string when reading fails.
    """
    try:
        return Path(abs_path).read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeDecodeError):
        return ""


def to_posix(path: str) -> str:
    """Normalize a path string to use forward slashes.

    @param path: Path string to normalize.
    @returns: POSIX-style path string.
    """
    return path.replace("\\", "/")
