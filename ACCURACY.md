# Accuracy

Benchmark snapshot generated from fixed-SHA repositories.

- Generated: 2026-05-14T17:06:25.005452+00:00
- Status: ok
- Regression threshold: 5.0%
- Corpus size: 3 repositories

## Aggregate parser metrics

| parser | precision | recall | false positives | hits | misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| css_parser | 1.0000 | 1.0000 | 0 | 3 | 0 |
| php_parser | 1.0000 | 1.0000 | 0 | 4 | 0 |
| python_parser | 0.1864 | 1.0000 | 48 | 11 | 0 |
| sql_parser | 1.0000 | 1.0000 | 0 | 2 | 0 |

## Repository corpus

| repository | sha | files scanned | parser buckets |
| --- | --- | ---: | ---: |
| psf/requests | v2.32.3 | 131 | 1 |
| pallets/flask | 3.0.3 | 249 | 1 |
| local/css-php-sql-fixtures | local-fixture-v1 | 3 | 3 |

## Thresholds

| scope | precision min | recall min | false positives max |
| --- | ---: | ---: | ---: |
| css_parser | 0.9 | 1.0 | n/a |
| default | 0.0 | 0.0 | n/a |
| php_parser | 0.75 | 1.0 | n/a |
| python_parser | 0.007 | 1.0 | n/a |
| sql_parser | 1.0 | 1.0 | n/a |

## Notes

- This corpus is intentionally small and is best treated as a reproducible smoke benchmark, not a complete product-accuracy claim.
- CSS, PHP, and SQL still lag the AST-backed Python and JS/TS paths; see PARSER_BACKENDS.md for the migration recommendation.
- Re-run with `python benchmarks/run.py --offline --accuracy-output ACCURACY.md` when the pinned repositories are already cloned locally.
