"""Compare per-file and batch Babel subprocess cost on a stable JS fixture.

Usage: python benchmarks/benchmark_babel_batch.py --count 40 --output benchmarks/babel_batch_baseline.json
The numbers are process-local wall times, normalized to 1,000 files; use a
representative repository corpus before making production capacity claims.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scanner.parser_dispatch import parse_file_report, parse_file_reports  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=40)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    path = str(ROOT / "tests" / "fixtures" / "graph_contract" / "example.js")
    paths = [path] * args.count
    started = time.perf_counter()
    singles = [parse_file_report(path) for path in paths]
    per_file = time.perf_counter() - started
    started = time.perf_counter()
    batch = parse_file_reports(paths)
    batched = time.perf_counter() - started
    if singles != batch:
        raise RuntimeError("Batch output differs from single-file output")
    output = {"fixture": "tests/fixtures/graph_contract/example.js", "count": args.count,
              "single_seconds_per_1000": round(per_file * 1000 / args.count, 3),
              "batch_seconds_per_1000": round(batched * 1000 / args.count, 3),
              "measurement": "same small fixture repeated; full report normalization; wall time on measuring machine"}
    text = json.dumps(output, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")


if __name__ == "__main__":
    main()
