"""Benchmark provenance and deterministic source freshness checks."""
from datetime import datetime, timezone
import hashlib
from functools import lru_cache
import json
import math
from pathlib import Path


@lru_cache(maxsize=512)
def _digest_file(path, modified, size):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def file_digest(path):
    path = Path(path)
    stat = path.stat()
    return _digest_file(str(path.resolve()), stat.st_mtime_ns, stat.st_size)


def parser_hashes(root):
    result = {}
    directory = Path(root) / "parsers"
    shared = directory / "line_numbers.py"
    for path in sorted(directory.glob("*_parser.py")):
        parts = [file_digest(path)]
        if shared.is_file():
            parts.append(file_digest(shared))
        if path.stem == "js_parser":
            for dependency in [directory / "js_ast_helper.mjs", *sorted((directory / "vendor").glob("*.cjs"))]:
                if dependency.is_file():
                    parts.append(file_digest(dependency))
        result[path.stem] = hashlib.sha256("".join(parts).encode()).hexdigest()
    return result


def corpus_hash(root):
    base = Path(root) / "benchmarks"
    digest = hashlib.sha256()
    for path in sorted([base / "repos.json", base / "expectations.json", *list((base / "fixtures").rglob("*"))]):
        if path.is_file():
            digest.update(path.relative_to(base).as_posix().encode())
            digest.update(file_digest(path).encode())
    return digest.hexdigest()


def expected_sample_size(metrics):
    """Return a valid nonnegative expected-symbol count, or zero."""
    def count(value):
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0 else 0
    if not isinstance(metrics, dict):
        return 0
    if "sample_size" in metrics:
        return count(metrics["sample_size"])
    return count(metrics.get("hits")) + count(metrics.get("misses"))


def freshness(payload, root, max_age_days=30, now=None):
    warnings = []
    if not isinstance(payload, dict):
        payload = {}
    now = now or datetime.now(timezone.utc)
    try:
        measured = datetime.fromisoformat(payload["generated_at"]).astimezone(timezone.utc)
        if (now - measured).total_seconds() > max_age_days * 86400:
            warnings.append("benchmark results exceed maximum age")
    except (KeyError, TypeError, ValueError):
        warnings.append("benchmark measurement date is missing or invalid")
    provenance = payload.get("provenance") or {}
    if not isinstance(provenance, dict):
        provenance = {}
    try:
        if provenance.get("parser_hashes") != parser_hashes(root):
            warnings.append("parser source changed since benchmark measurement")
        if provenance.get("corpus_hash") != corpus_hash(root):
            warnings.append("benchmark corpus changed since measurement")
    except OSError:
        warnings.append("benchmark source provenance is unavailable")
    return warnings
