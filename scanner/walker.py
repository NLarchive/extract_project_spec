"""Filesystem walking and .gitignore filtering helpers."""

from __future__ import annotations

import fnmatch
import os
from typing import Callable, FrozenSet, Iterable, List, Optional, Set, Tuple

__all__ = [
    "GitignoreFilter",
    "walk_project",
    "find_git_root",
    "default_project_root",
    "build_flat_listing",
    "build_folder_structure_lines",
    "build_tree",
]

# Files always excluded regardless of .gitignore (lock files, generated artifacts).
_ALWAYS_SKIP_FILES: FrozenSet[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "composer.lock",
        "Pipfile.lock",
    }
)

# Directories always excluded regardless of .gitignore.
_ALWAYS_SKIP_DIRS: FrozenSet[str] = frozenset(
    {
        "__pycache__",
        ".issues",
        ".tasks",
        ".venv",
        "venv",
        "env",
        ".env",
        ".tox",
        ".git",
        ".svn",
        ".hg",
        "node_modules",
        "vendor",
        ".idea",
        ".vscode",
        "dist",
        "build",
        ".cache",
        ".pytest_cache",
        ".hypothesis",
        "playwright-report",
        "test-results",
        "output",
        "artifacts",
        "coverage",
        ".nyc_output",
        "logs",
        "tmp",
        "temp",
    }
)


def _find_git_root(start_dir: str) -> str | None:
    """Walk upward from a directory to find the nearest Git root."""
    current = os.path.normpath(os.path.abspath(start_dir))
    while True:
        if os.path.isdir(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def find_git_root(start_dir: str) -> str | None:
    """Walk upward from a directory to find the nearest Git root."""
    return _find_git_root(start_dir)


class GitignoreFilter:
    """Minimal .gitignore semantics using fnmatch (no external deps)."""

    def __init__(self, root: str, root_only: bool = False) -> None:
        """Initialize a gitignore filter scoped to a project root.

        @param root: Root directory whose ignore rules should be applied.
        @param root_only: When True, load only ignore files beneath root.
        """
        self.root = os.path.normpath(os.path.abspath(root))
        self._rules: List[Tuple[str, str, bool, bool]] = []
        self._loaded: Set[str] = set()
        if root_only:
            self._load(self.root)
        else:
            git_root = _find_git_root(self.root)
            start = git_root if git_root else self.root
            self._load_cascade(start, self.root)

    def _load_cascade(self, from_dir: str, to_dir: str) -> None:
        """Load .gitignore files from one directory down to another.

        @param from_dir: Starting directory for cascade loading.
        @param to_dir: Descendant directory where loading should stop.
        """
        self._load(from_dir)
        if os.path.normpath(from_dir) == os.path.normpath(to_dir):
            return
        try:
            rel = os.path.relpath(to_dir, from_dir)
        except ValueError:
            return
        current = from_dir
        for part in rel.split(os.sep):
            current = os.path.join(current, part)
            self._load(current)

    def maybe_load(self, directory: str) -> None:
        """Load a directory-local .gitignore file if not already seen.

        @param directory: Directory whose .gitignore should be loaded on demand.
        """
        norm = os.path.normpath(os.path.abspath(directory))
        if norm not in self._loaded:
            self._load(norm)

    def _load(self, directory: str) -> None:
        """Load ignore rules from one directory-level .gitignore file.

        @param directory: Directory whose .gitignore file should be parsed.
        """
        norm = os.path.normpath(os.path.abspath(directory))
        if norm in self._loaded:
            return
        self._loaded.add(norm)
        gi_path = os.path.join(directory, ".gitignore")
        if not os.path.isfile(gi_path):
            return
        try:
            with open(gi_path, "r", encoding="utf-8", errors="replace") as fh:
                for raw in fh:
                    line = raw.rstrip("\n")
                    if not line or line.startswith("#"):
                        continue
                    negation = line.startswith("!")
                    pattern = line[1:].strip() if negation else line.strip()
                    dir_only = pattern.endswith("/")
                    if dir_only:
                        pattern = pattern[:-1]
                    self._rules.append((pattern, norm, negation, dir_only))
        except OSError:
            pass

    def _matches_rule(
        self,
        abs_path: str,
        pattern: str,
        base: str,
        dir_only: bool,
        is_dir: bool,
    ) -> bool:
        """Return True when a concrete path matches one ignore rule.

        @param abs_path: Absolute path being tested.
        @param pattern: Normalized ignore pattern from a .gitignore file.
        @param base: Directory that owns the ignore rule.
        @param dir_only: Whether the rule matches directories only.
        @param is_dir: Whether abs_path currently points to a directory.
        @returns: True when the rule matches the provided path.
        """
        if dir_only and not is_dir:
            return False
        name = os.path.basename(abs_path)
        try:
            rel = os.path.relpath(abs_path, base).replace("\\", "/")
        except ValueError:
            return False
        if rel.startswith(".."):
            return False

        if "/" in pattern:
            pat = pattern.lstrip("/")
            return fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat + "/**")

        if fnmatch.fnmatch(name, pattern):
            return True
        for part in rel.split("/")[:-1]:
            if fnmatch.fnmatch(part, pattern):
                return True
        return False

    def is_ignored(self, abs_path: str) -> bool:
        """Return True when a path should be excluded by loaded ignore rules.

        @param abs_path: Absolute file or directory path to test.
        @returns: True when the path is ignored after evaluating all rules.
        """
        is_dir = os.path.isdir(abs_path)
        result = False
        for pattern, base, negation, dir_only in self._rules:
            if self._matches_rule(abs_path, pattern, base, dir_only, is_dir):
                result = not negation
        return result


def walk_project(root: str, gi: GitignoreFilter, *, max_files: Optional[int] = None,
                 max_total_bytes: Optional[int] = None,
                 exclude_paths: Optional[Iterable[str]] = None,
                 validate_path: Optional[Callable[[str], None]] = None) -> List[Tuple[str, str]]:
    """Walk a project tree with optional file-count and aggregate-size bounds."""
    if max_files is not None and max_files < 1:
        raise ValueError("max_files must be positive")
    if max_total_bytes is not None and max_total_bytes < 1:
        raise ValueError("max_total_bytes must be positive")
    skipped = {os.path.normcase(os.path.abspath(path)) for path in (exclude_paths or [])}
    total_bytes = 0
    collected: List[Tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        gi.maybe_load(dirpath)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _ALWAYS_SKIP_DIRS and not gi.is_ignored(os.path.join(dirpath, d))
        )
        for fname in sorted(filenames):
            if fname in _ALWAYS_SKIP_FILES:
                continue
            abs_path = os.path.join(dirpath, fname)
            if gi.is_ignored(abs_path) or os.path.normcase(os.path.abspath(abs_path)) in skipped:
                continue
            if validate_path is not None:
                validate_path(abs_path)
            if max_total_bytes is not None:
                try:
                    total_bytes += os.path.getsize(abs_path)
                except FileNotFoundError:
                    continue
                if total_bytes > max_total_bytes:
                    raise ValueError(f"Scan exceeds the {max_total_bytes} total-byte limit.")
            if max_files is not None and len(collected) >= max_files:
                raise ValueError(f"Scan exceeds the {max_files} file limit.")
            rel_path = os.path.relpath(abs_path, root)
            collected.append((abs_path, rel_path))
    return collected


def _default_project_root() -> str:
    """Pick a sensible default root for the current working directory."""
    cwd = os.getcwd()
    return _find_git_root(cwd) or cwd


def default_project_root() -> str:
    """Pick a sensible default root for the current working directory."""
    return _default_project_root()


def _build_flat_listing(
    root: str,
    gi: GitignoreFilter,
    output_path: Optional[str] = None,
    exclude_paths: Optional[Iterable[str]] = None,
    max_files: Optional[int] = None,
    max_total_bytes: Optional[int] = None,
) -> List[str]:
    """Return a flat sorted listing of directories and files under a root."""
    exclusions = list(exclude_paths or []) + ([output_path] if output_path else [])
    files = walk_project(root, gi, max_files=max_files, max_total_bytes=max_total_bytes, exclude_paths=exclusions)
    skipped = {os.path.normcase(os.path.normpath(path)) for path in (exclude_paths or [])}
    if output_path:
        skipped.add(os.path.normcase(os.path.normpath(output_path)))
    dirs: Set[str] = set()
    file_paths: List[str] = []
    for abs_path, rel_path in files:
        if os.path.normcase(os.path.normpath(abs_path)) in skipped:
            continue
        rel_norm = os.path.normpath(rel_path)
        parent = os.path.dirname(rel_norm)
        while parent:
            dirs.add(parent)
            parent = os.path.dirname(parent)
        file_paths.append(rel_norm)
    listing = sorted(dirs, key=lambda path: path.lower())
    listing.extend(sorted(file_paths, key=lambda path: path.lower()))
    return listing


def build_flat_listing(
    root: str,
    gi: GitignoreFilter,
    output_path: Optional[str] = None,
) -> List[str]:
    """Return a flat sorted listing of directories and files under a root."""
    return _build_flat_listing(root, gi, output_path=output_path)


def _build_folder_structure_lines(
    root: str,
    gi: GitignoreFilter,
    output_path: Optional[str] = None,
    exclude_paths: Optional[Iterable[str]] = None,
    max_files: Optional[int] = None,
    max_total_bytes: Optional[int] = None,
) -> List[str]:
    """Return the rendered folder structure listing using relative paths."""
    return [
        rel_path.replace("\\", "/")
        for rel_path in _build_flat_listing(root, gi, output_path=output_path, exclude_paths=exclude_paths,
                                    max_files=max_files, max_total_bytes=max_total_bytes)
    ]


def build_folder_structure_lines(
    root: str,
    gi: GitignoreFilter,
    output_path: Optional[str] = None,
    exclude_paths: Optional[Iterable[str]] = None,
    max_files: Optional[int] = None,
    max_total_bytes: Optional[int] = None,
) -> List[str]:
    """Return the rendered folder structure listing using relative paths."""
    return _build_folder_structure_lines(root, gi, output_path=output_path, exclude_paths=exclude_paths,
                                         max_files=max_files, max_total_bytes=max_total_bytes)


def _build_tree(
    directory: str,
    gi: GitignoreFilter,
    prefix: str = "",
    depth: int = 0,
    max_depth: int = 6,
) -> List[str]:
    """Build a printable tree representation for a directory hierarchy."""
    if max_depth > 0 and depth >= max_depth:
        return [f"{prefix}    ..."]
    gi.maybe_load(directory)
    lines: List[str] = []
    try:
        raw = sorted(os.listdir(directory))
    except PermissionError:
        return lines
    items: List[Tuple[str, str, bool]] = []
    for name in raw:
        abs_p = os.path.join(directory, name)
        is_dir = os.path.isdir(abs_p)
        if is_dir and name in _ALWAYS_SKIP_DIRS:
            continue
        if not is_dir and name in _ALWAYS_SKIP_FILES:
            continue
        if gi.is_ignored(abs_p):
            continue
        items.append((name, abs_p, is_dir))
    for i, (name, abs_p, is_dir) in enumerate(items):
        last = i == len(items) - 1
        connector = "└── " if last else "├── "
        ext_prefix = "    " if last else "│   "
        lines.append(f"{prefix}{connector}{name}{'/' if is_dir else ''}")
        if is_dir:
            lines.extend(
                _build_tree(abs_p, gi, prefix + ext_prefix, depth + 1, max_depth)
            )
    return lines


def build_tree(
    directory: str,
    gi: GitignoreFilter,
    prefix: str = "",
    depth: int = 0,
    max_depth: int = 6,
) -> List[str]:
    """Build a printable tree representation for a directory hierarchy."""
    return _build_tree(directory, gi, prefix=prefix, depth=depth, max_depth=max_depth)
