"""Benchmark runner for extract_project_spec.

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
from typing import Any, Dict, List, cast

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "repos.json"
RESULTS_PATH = ROOT / "results.json"
EXPECTATIONS_PATH = ROOT / "expectations.json"
REPOS_DIR = ROOT / "repos"
DEFAULT_THRESHOLD = 5.0


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _run(command: List[str], cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def _ensure_repo(entry: Dict[str, str]) -> Path:
    repo_name = entry["name"].split("/")[-1]
    repo_path = REPOS_DIR / repo_name
    if repo_path.exists():
        _run(["git", "fetch", "--tags", "origin"], cwd=repo_path)
    else:
        repo_path.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "clone", entry["clone_url"], str(repo_path)])
    _run(["git", "checkout", entry["sha"]], cwd=repo_path)
    return repo_path


def _build_file_reports(repo_path: Path) -> List[Dict[str, Any]]:
    if str(ROOT.parent) not in sys.path:
        sys.path.insert(0, str(ROOT.parent))
    import app  # noqa: WPS433

    gi = app.GitignoreFilter(str(repo_path), root_only=True)
    reports: List[Dict[str, Any]] = []
    for abs_path, rel_path in app.walk_project(str(repo_path), gi):
        report = app.parse_file_report(abs_path)
        parser = cast(Dict[str, Any], report.get("parser") or {})
        defs = [
            cast(str, item.get("name"))
            for item in cast(List[Dict[str, Any]], report.get("defs") or [])
            if item.get("type") != "note" and item.get("name")
        ]
        reports.append(
            {
                "path": rel_path.replace("\\", "/"),
                "parser": parser.get("module_name", "unknown"),
                "defs": defs,
            }
        )
    return reports


def _score_repo(repo_name: str, reports: List[Dict[str, Any]], expectations: Dict[str, Any]) -> Dict[str, Dict[str, int]]:
    per_parser: Dict[str, Dict[str, int]] = defaultdict(lambda: {"hits": 0, "misses": 0, "false_positives": 0})
    expected_entries = expectations.get(repo_name, {})
    expected_by_path = {item["path"]: item for item in expected_entries.get("files", [])}

    for report in reports:
        parser_name = report["parser"]
        path = report["path"]
        actual_defs = set(report["defs"])
        expected_defs = set(expected_by_path.get(path, {}).get("expected_defs", []))
        per_parser[parser_name]["hits"] += len(actual_defs & expected_defs)
        per_parser[parser_name]["misses"] += len(expected_defs - actual_defs)
        per_parser[parser_name]["false_positives"] += len(actual_defs - expected_defs)

    return dict(per_parser)


def _merge_totals(repo_scores: List[Dict[str, Dict[str, int]]]) -> Dict[str, Dict[str, float]]:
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Run extract_project_spec parser benchmarks.")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD, help="Regression threshold in percent.")
    parser.add_argument("--clean", action="store_true", help="Delete cloned benchmark repositories before running.")
    args = parser.parse_args()

    if args.clean and REPOS_DIR.exists():
        shutil.rmtree(REPOS_DIR)

    manifest = _load_json(MANIFEST_PATH, {"repos": []})
    expectations = _load_json(EXPECTATIONS_PATH, {})
    previous_results = _load_json(RESULTS_PATH, {})

    repo_summaries: List[Dict[str, Any]] = []
    repo_scores: List[Dict[str, Dict[str, int]]] = []
    for entry in manifest.get("repos", []):
        repo_path = _ensure_repo(entry)
        reports = _build_file_reports(repo_path)
        score = _score_repo(entry["name"], reports, expectations)
        repo_scores.append(score)
        repo_summaries.append(
            {
                "name": entry["name"],
                "sha": entry["sha"],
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
    }
    regressions = _compare_with_previous(previous_results, results, args.threshold)
    if regressions:
        results["regressions"] = regressions

    with RESULTS_PATH.open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)

    if regressions:
        raise SystemExit("\n".join(regressions))


if __name__ == "__main__":
    main()
