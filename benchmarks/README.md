# Benchmarks

This directory contains the curated benchmark corpus used to track parser quality over time.

## Contents

- `repos.json`: fixed repository manifest with repo URLs and pinned SHAs.
- `expectations.json`: expected definitions for the curated files plus threshold rules for CI.
- `results.json`: last verified benchmark run committed to the repository.
- `run.py`: benchmark runner that clones the repos, scans them, scores parser output, and writes `results.json`.

## Reproducing a run

```powershell
python benchmarks/run.py
```

The runner reuses `benchmarks/repos/` when present and checks out the pinned SHA for each repository before scanning.

## Interpreting results

The generated `results.json` contains:

- repository-level hit, miss, and false-positive counts per parser
- merged parser precision and recall across the corpus
- regression notes when a parser drops below the previous committed baseline
- threshold violations when a parser falls below the expectations declared in `expectations.json`

Scoring is intentionally limited to files explicitly listed in `expectations.json` so precision and recall are measured against curated benchmark targets instead of every parsed symbol in a repository.

The current corpus is intentionally small. It is useful as a reproducible smoke baseline, not as a full accuracy benchmark.

To cover parser families that are under-represented in third-party repos, the corpus also includes local fixtures in `benchmarks/fixtures/css_php_sql/`.

## Adding repositories

1. Add a manifest entry to `repos.json` with the repo name, clone URL, and fixed SHA.
2. Add or update expectation files in `expectations.json` for the definitions that should be counted as hits.
3. Run `python benchmarks/run.py` and commit the updated `results.json`.
4. If the new repo introduces a stable parser threshold, add it under `thresholds` in `expectations.json`.
