"""Benchmark runner for map_project.

Clones fixed-SHA repositories, runs the extractor, and aggregates parser hit,
miss, and false-positive counts from a curated expectation file when present.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, cast

if TYPE_CHECKING:
    from scanner.report_contracts import FileReport

# Directory that contains the benchmark runner and its committed artifacts.
ROOT = Path(__file__).resolve().parent
# Manifest of benchmark repositories and their pinned SHAs.
MANIFEST_PATH = ROOT / "repos.json"
# Output JSON containing the last verified aggregate benchmark results.
RESULTS_PATH = ROOT / "results.json"
# Expected parser hits and threshold configuration for regression checks.
EXPECTATIONS_PATH = ROOT / "expectations.json"
# Local clone cache for benchmark repositories.
REPOS_DIR = ROOT / "repos"
# Published markdown summary generated from benchmark results.
ACCURACY_PATH = ROOT.parent / "ACCURACY.md"
# Default allowed recall regression percentage versus the previous baseline.
DEFAULT_THRESHOLD = 5.0


def _load_json(path: Path, default: Any) -> Any:
    """Return parsed JSON from *path* or *default* when the file does not exist."""
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _run(command: List[str], cwd: Path | None = None) -> None:
    """Run a subprocess command and raise on non-zero exit status."""
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def _run_capture(command: List[str], cwd: Path | None = None) -> str:
    """Run a subprocess command and return stripped stdout text."""
    completed = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _ref_is_available(repo_path: Path, ref: str) -> bool:
    """Return True when a Git ref is already present in a local repository."""
    try:
        _run_capture(["git", "rev-parse", "--verify", f"{ref}^{{commit}}"], cwd=repo_path)
    except subprocess.CalledProcessError:
        return False
    return True


def _ensure_repo(entry: Dict[str, str], offline: bool = False) -> Path:
    """Clone or update one benchmark repository and checkout its pinned SHA."""
    local_path = str(entry.get("local_path") or "").strip()
    if local_path:
        resolved = (ROOT.parent / local_path).resolve()
        if not resolved.is_dir():
            raise SystemExit(f"benchmark local_path does not exist: {resolved}")
        return resolved

    repo_name = entry["name"].split("/")[-1]
    repo_path = REPOS_DIR / repo_name
    if repo_path.exists():
        if not offline:
            try:
                _run(["git", "fetch", "--tags", "origin"], cwd=repo_path)
            except subprocess.CalledProcessError:
                if not _ref_is_available(repo_path, entry["sha"]):
                    raise
        elif not _ref_is_available(repo_path, entry["sha"]):
            raise SystemExit(
                f"offline mode cannot resolve {entry['name']} at {entry['sha']} from {repo_path}"
            )
    else:
        if offline:
            raise SystemExit(
                f"offline mode requires an existing clone for {entry['name']} under {repo_path}"
            )
        repo_path.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "clone", entry["clone_url"], str(repo_path)])
    _run(["git", "checkout", "--force", entry["sha"]], cwd=repo_path)
    return repo_path


def _build_file_reports(repo_path: Path) -> List[FileReport]:
    """Scan one repository and return normalized file reports."""
    if str(ROOT.parent) not in sys.path:
        sys.path.insert(0, str(ROOT.parent))
    from scanner import parser_dispatch, walker  # noqa: WPS433
    from scanner.report_contracts import FileReport as _FR, as_file_report  # noqa: WPS433

    gi = walker.GitignoreFilter(str(repo_path), root_only=True)
    reports: List[_FR] = []
    for abs_path, rel_path in walker.walk_project(str(repo_path), gi):
        report = dict(parser_dispatch.parse_file_report(abs_path))
        report["path"] = rel_path.replace("\\", "/")
        reports.append(as_file_report(report))
    return reports


def _score_repo(repo_name: str, reports: List[FileReport], expectations: Dict[str, Any]) -> Dict[str, Dict[str, int]]:
    """Score one repository by parser hits, misses, and false positives."""
    per_parser: Dict[str, Dict[str, int]] = defaultdict(lambda: {"hits": 0, "misses": 0, "false_positives": 0})
    expected_entries = expectations.get(repo_name, {})
    expected_by_path = {item["path"]: item for item in expected_entries.get("files", [])}
    report_by_path = {str(report.get("path") or ""): report for report in reports}

    # Score only curated files so precision/recall are measured against explicit expectations.
    for path, expected in expected_by_path.items():
        report = report_by_path.get(path)
        parser_meta = cast(Dict[str, Any], report.get("parser") or {}) if report else {}
        parser_name = parser_meta.get("module_name", "unknown")
        actual_defs = set(
            cast(str, item.get("name"))
            for item in cast(List[Dict[str, Any]], report.get("defs") or [])
            if item.get("type") != "note" and item.get("name")
        ) if report else set()
        expected_defs = set(expected.get("expected_defs", []))
        per_parser[parser_name]["hits"] += len(actual_defs & expected_defs)
        per_parser[parser_name]["misses"] += len(expected_defs - actual_defs)
        per_parser[parser_name]["false_positives"] += len(actual_defs - expected_defs)

    return dict(per_parser)


def _merge_totals(repo_scores: List[Dict[str, Dict[str, int]]]) -> Dict[str, Dict[str, float]]:
    """Merge per-repo parser counters and compute precision/recall aggregates."""
    totals: Dict[str, Dict[str, float]] = defaultdict(lambda: {"hits": 0.0, "misses": 0.0, "false_positives": 0.0, "precision": 0.0, "recall": 0.0})
    for repo_score in repo_scores:
        for parser_name, counts in repo_score.items():
            totals[parser_name]["hits"] += counts["hits"]
            totals[parser_name]["misses"] += counts["misses"]
            totals[parser_name]["false_positives"] += counts["false_positives"]

    for parser_name, counts in totals.items():
        hits = counts["hits"]
        misses = counts["misses"]
        false_positives = counts["false_positives"]
        counts["precision"] = 0.0 if hits + false_positives == 0 else round(hits / (hits + false_positives), 4)
        counts["recall"] = 0.0 if hits + misses == 0 else round(hits / (hits + misses), 4)
    return dict(totals)


def _compare_with_previous(previous: Dict[str, Any], current: Dict[str, Any], threshold_percent: float) -> List[str]:
    """Return recall regressions that exceed the configured percentage threshold."""
    regressions: List[str] = []
    previous_parsers = previous.get("parsers", {})
    current_parsers = current.get("parsers", {})
    for parser_name, current_counts in current_parsers.items():
        previous_counts = previous_parsers.get(parser_name)
        if not previous_counts:
            continue
        previous_recall = float(previous_counts.get("recall", 0.0))
        current_recall = float(current_counts.get("recall", 0.0))
        drop_percent = (previous_recall - current_recall) * 100
        if drop_percent >= threshold_percent:
            regressions.append(
                f"{parser_name} recall regressed by {drop_percent:.2f}% ({previous_recall:.4f} -> {current_recall:.4f})"
            )
    return regressions


def _check_thresholds(current: Dict[str, Any], expectations: Dict[str, Any]) -> List[str]:
    """Validate parser metrics against explicit expectations thresholds."""
    violations: List[str] = []
    current_parsers = current.get("parsers", {})
    thresholds = expectations.get("thresholds", {})

    default_thresholds = thresholds.get("default", {}) if isinstance(thresholds, dict) else {}
    for parser_name, counts in current_parsers.items():
        parser_thresholds = dict(default_thresholds)
        if isinstance(thresholds, dict) and isinstance(thresholds.get(parser_name), dict):
            parser_thresholds.update(thresholds[parser_name])

        precision_min = parser_thresholds.get("precision_min")
        recall_min = parser_thresholds.get("recall_min")
        false_positives_max = parser_thresholds.get("false_positives_max")

        if precision_min is not None and float(counts.get("precision", 0.0)) < float(precision_min):
            violations.append(
                f"{parser_name} precision {float(counts.get('precision', 0.0)):.4f} is below minimum {float(precision_min):.4f}"
            )
        if recall_min is not None and float(counts.get("recall", 0.0)) < float(recall_min):
            violations.append(
                f"{parser_name} recall {float(counts.get('recall', 0.0)):.4f} is below minimum {float(recall_min):.4f}"
            )
        if false_positives_max is not None and float(counts.get("false_positives", 0.0)) > float(false_positives_max):
            violations.append(
                f"{parser_name} false positives {float(counts.get('false_positives', 0.0)):.0f} exceed maximum {float(false_positives_max):.0f}"
            )

    return violations


def _results_status(results: Dict[str, Any]) -> str:
    """Return a high-level status label for one benchmark result set."""
    if results.get("regressions") or results.get("threshold_violations"):
        return "needs attention"
    return str(results.get("status") or "ok")


def _render_accuracy_markdown(results: Dict[str, Any], expectations: Dict[str, Any]) -> str:
    """Render benchmark results as a publishable Markdown report."""
    repos = cast(List[Dict[str, Any]], results.get("repos") or [])
    parsers = cast(Dict[str, Dict[str, Any]], results.get("parsers") or {})
    thresholds = cast(Dict[str, Dict[str, Any]], expectations.get("thresholds") or {})
    lines = [
        "# Accuracy",
        "",
        "Benchmark snapshot generated from fixed-SHA repositories.",
        "",
        f"- Generated: {results.get('generated_at', 'unknown')}",
        f"- Status: {_results_status(results)}",
        f"- Regression threshold: {results.get('threshold_percent', 'n/a')}%",
        f"- Corpus size: {len(repos)} repositories",
        "",
        "## Aggregate parser metrics",
        "",
        "| parser | precision | recall | false positives | hits | misses |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]

    for parser_name in sorted(parsers):
        counts = parsers[parser_name]
        lines.append(
            "| "
            f"{parser_name} | {float(counts.get('precision', 0.0)):.4f} | {float(counts.get('recall', 0.0)):.4f} | "
            f"{int(float(counts.get('false_positives', 0.0)))} | {int(float(counts.get('hits', 0.0)))} | {int(float(counts.get('misses', 0.0)))} |"
        )

    lines += [
        "",
        "## Repository corpus",
        "",
        "| repository | sha | files scanned | parser buckets |",
        "| --- | --- | ---: | ---: |",
    ]
    for repo in repos:
        lines.append(
            f"| {repo.get('name', 'unknown')} | {repo.get('sha', 'unknown')} | {int(repo.get('file_count', 0))} | {len(repo.get('parsers', {}))} |"
        )

    if thresholds:
        lines += [
            "",
            "## Thresholds",
            "",
            "| scope | precision min | recall min | false positives max |",
            "| --- | ---: | ---: | ---: |",
        ]
        for scope in sorted(thresholds):
            rule = thresholds[scope]
            lines.append(
                f"| {scope} | {rule.get('precision_min', 'n/a')} | {rule.get('recall_min', 'n/a')} | {rule.get('false_positives_max', 'n/a')} |"
            )

    regressions = cast(List[str], results.get("regressions") or [])
    threshold_violations = cast(List[str], results.get("threshold_violations") or [])
    if regressions or threshold_violations:
        lines += ["", "## Exceptions", ""]
        for item in regressions:
            lines.append(f"- Regression: {item}")
        for item in threshold_violations:
            lines.append(f"- Threshold violation: {item}")

    lines += [
        "",
        "## Notes",
        "",
        "- This corpus is intentionally small and is best treated as a reproducible smoke benchmark, not a complete product-accuracy claim.",
        "- CSS, PHP, and SQL still lag the AST-backed Python and JS/TS paths; see PARSER_BACKENDS.md for the migration recommendation.",
        "- Re-run with `python benchmarks/run.py --offline --accuracy-output ACCURACY.md` when the pinned repositories are already cloned locally.",
        "",
    ]
    return "\n".join(lines)


def _write_accuracy_report(path: Path, results: Dict[str, Any], expectations: Dict[str, Any]) -> None:
    """Write the Markdown accuracy report next to the committed JSON results."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_render_accuracy_markdown(results, expectations), encoding="utf-8")


def main() -> None:
    """Run benchmark repositories, write aggregated results, and fail on regressions."""
    parser = argparse.ArgumentParser(description="Run map_project parser benchmarks.")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD, help="Regression threshold in percent.")
    parser.add_argument("--clean", action="store_true", help="Delete cloned benchmark repositories before running.")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Do not fetch remotes; reuse existing clones and pinned refs only.",
    )
    parser.add_argument(
        "--accuracy-output",
        default=str(ACCURACY_PATH),
        help="Markdown path for the published accuracy summary.",
    )
    parser.add_argument("--check-freshness", action="store_true", help="Check committed results without running repositories.")
    parser.add_argument("--max-age-days", type=int, default=30)
    parser.add_argument("--fail-stale", action="store_true", help="Fail when the freshness check reports stale evidence.")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT.parent))
    from scanner.benchmark_provenance import freshness, parser_hashes, corpus_hash
    from scanner.version import VERSION
    if args.max_age_days < 1:
        parser.error("max-age-days must be positive")
    if args.check_freshness:
        warnings = freshness(_load_json(RESULTS_PATH, {}), ROOT.parent, args.max_age_days)
        for warning in warnings:
            print(f"Warning: {warning}")
        if warnings and args.fail_stale:
            raise SystemExit(1)
        return

    if args.clean and REPOS_DIR.exists():
        shutil.rmtree(REPOS_DIR)

    manifest = _load_json(MANIFEST_PATH, {"repos": []})
    expectations = _load_json(EXPECTATIONS_PATH, {})
    previous_results = _load_json(RESULTS_PATH, {})

    repo_summaries: List[Dict[str, Any]] = []
    repo_scores: List[Dict[str, Dict[str, int]]] = []
    measured_scores: List[Dict[str, Dict[str, int]]] = []
    for entry in manifest.get("repos", []):
        repo_path = _ensure_repo(entry, offline=args.offline)
        reports = _build_file_reports(repo_path)
        score = _score_repo(entry["name"], reports, expectations)
        repo_scores.append(score)
        if not entry.get("local_path"):
            measured_scores.append(score)
        repo_summaries.append(
            {
                "name": entry["name"],
                "sha": entry.get("sha", "local"),
                "path": str(repo_path),
                "parsers": score,
                "file_count": len(reports),
            }
        )

    results: Dict[str, Any] = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "threshold_percent": args.threshold,
        "repos": repo_summaries,
        "parsers": _merge_totals(repo_scores),
        "measured_parsers": _merge_totals(measured_scores),
    }
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT.parent, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    results["provenance"] = {"extractor_version": VERSION, "extractor_commit": commit,
                             "corpus_hash": corpus_hash(ROOT.parent), "parser_hashes": parser_hashes(ROOT.parent)}
    for group in ("parsers", "measured_parsers"):
        for metrics in results[group].values():
            metrics["sample_size"] = int(metrics.get("hits", 0) + metrics.get("misses", 0))
    regressions = _compare_with_previous(previous_results, results, args.threshold)
    threshold_violations = _check_thresholds(results, expectations)
    if regressions:
        results["regressions"] = regressions
    if threshold_violations:
        results["threshold_violations"] = threshold_violations

    with RESULTS_PATH.open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)

    _write_accuracy_report(Path(args.accuracy_output), results, expectations)

    failures = regressions + threshold_violations
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    main()
