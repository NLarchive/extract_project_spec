# extract_project_spec

`extract_project_spec` generates a Markdown inventory of this repository and writes it to `PROJECT_SPEC.md`.

The repository now also ships:

- A versioned Python API under `extract_project_spec`
- A stdlib HTTP API under `api_server.py` with a checked-in `openapi.json` contract
- A declarative parser registry via `register_parser(...)`
- A self-contained HTML viewer via `--output-html`
- A benchmark scaffold under `benchmarks/`
- An MIT `LICENSE`

The report includes:

- Directory structure
- File-level summaries when a module/page/comment summary can be inferred
- Parsed source definitions
- JSDoc-derived docstrings for functions, methods, classes, and selected test sections
- Relations structure inferred from imports and linked assets
- Flow structure inferred from code-symbol roles such as read/build/write/render
- Provider-defined HTTP endpoints inferred from server/worker route declarations
- JSON top-level keys
- YAML top-level keys and GitHub Actions jobs
- Extracted HTML headings and structural sections
- Extracted CSS selectors and variables

The goal is not to produce full API-reference prose. The goal is to produce a stable, searchable project map that makes gaps visible.

## Output Behavior

Each parsed entry is rendered with a short docstring preview in `«...»`.

When a file-level summary is available, the file section also starts with a `[file-summary]` line before the symbol list.

- If a symbol has a parseable docstring, the first non-tag JSDoc line is shown.
- If a symbol has no docstring, the report shows `«docstring: none»` by default.
- You can override or suppress that label with CLI flags.

Example output:

```md
structure from src/core/cacheMemory.js:
		export class CacheMemory  «Fixed-size in-memory LRU cache backed by a Map.»
				set(key, value)  «Store a deep clone of value under key; evicts the oldest entry when at capacity.»
```

## Official Docstring Format

For JavaScript and TypeScript, use JSDoc blocks placed immediately above the symbol or suite section.

The extractor currently reads the first non-`@` line from the nearest preceding `/** ... */` block.

Use this format for code symbols:

```js
/**
 * Normalize and validate a raw appointment input object.
 * @param {object} input
 * @returns {object}
 */
export function normalizeAppointment(input) {
	// ...
}
```

Use the same format for test suite sections when you want the suite intent to appear in `PROJECT_SPEC.md`:

```js
/**
 * Verify scheduler edge cases around validation and recurrence expansion.
 */
describe('schedulerEngine edge cases', () => {
	// ...
});
```

For Playwright suite sections, place the JSDoc block directly above `test.describe(...)`:

```js
/**
 * Cover the full appointment lifecycle in the browser.
 */
test.describe('Full user journey', () => {
	// ...
});
```

The generated report will render suite entries by their title/name, not by repeating the `describe(...)` call. That keeps the output more universal and readable across languages.

```js
/**
 * Render the appointment list.
 */
export function renderAppointmentList(root, appointments) {
	// ...
}
```

This does not get extracted as a docstring:

```js
/* Render the appointment list. */
export function renderAppointmentList(root, appointments) {
	// ...
}
```

## Supported File Types

Current parser dispatch supports:

- JavaScript / TypeScript: `.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`
- Jupyter Notebooks: `.ipynb`
- Kotlin / Android Kotlin: `.kt`, `.kts`
- Java: `.java`
- JSON: `.json`
- YAML: `.yml`, `.yaml`
- HTML
- CSS / SCSS / SASS
- Python
- Markdown
- SQL
- CSV / TSV: `.csv`, `.tsv`

Large files over the configured size threshold are noted and skipped.

## CLI Usage

Run from the repository root:

```powershell
npm install
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md
```

`npm install` is required once so the AST-backed JS/TS parser can use the local `@babel/parser` dependency declared in `package.json`.

Available options:

- `--root ROOT`: project root directory to scan
- `--output OUTPUT`: output Markdown path
- `--no-tree`: skip the directory-tree section
- `--max-depth N`: directory-tree depth limit; `0` means unlimited
- `--missing-doc-label LABEL`: replace the default `docstring: none` label
- `--exclude-tests`: skip files under `tests/`
- Companion `PROJECT_DOCS.md`: the extractor now writes a companion missing-docstring audit file next to the main spec output.
- `--exclude-data`: skip JSON and YAML files under `data/`
- `--only-exports`: keep exported/public-facing symbols plus non-code structural items
- `--no-file-summary`: omit inferred `[file-summary]` lines
- `--no-relations`: omit the `## Relations structure` section
- `--no-flow`: omit the `## Flow structure` section
- `--no-apis`: omit the `## API endpoints` section
- `--verbose`: print per-file definition counts to stderr while generating
- `--fail-on-guarded`: exit non-zero when any scanned file is parsed below confidence `0.70`
- `--output-html PATH`: write a self-contained HTML report with folder structure, file cards, trust badges, relations, flow, and API sections

Examples:

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --exclude-tests
```

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --missing-doc-label ""
```

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --only-exports --exclude-data
```

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --no-relations --no-flow
```

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --no-apis
```

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --output-html PROJECT_SPEC.html
```

```powershell
python extract_project_spec/app.py --root . --output PROJECT_SPEC.md --fail-on-guarded
```

## HTTP API

The repository now ships a lightweight JSON API using only Python's standard library server stack.

Run it locally:

```powershell
python api_server.py --host 127.0.0.1 --port 8000
```

Available service routes:

- `GET /api/health`: service health and version metadata
- `POST /api/parse-file`: parse one file and return the normalized file report
- `POST /api/scan`: scan a project root and return structure, feature exposure, and optional graph/OpenAPI payloads
- `GET /openapi.json`: service contract for the HTTP API itself

Example request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/scan -ContentType application/json -Body '{"root":"D:\\tool\\extract_project_spec","include_graph":true}'
```

The checked-in `openapi.json` file documents this HTTP layer for external tooling and removes the self-scan gap where the project previously suggested adding an API contract.

## Docker

The repository now includes a runtime-oriented `Dockerfile` and `.dockerignore`.

Build and run the container:

```powershell
docker build -t extract-project-spec .
docker run --rm -p 8000:8000 extract-project-spec
```

The image installs Python dependencies plus the local Node/Babel dependency chain so JavaScript and TypeScript parsing still works inside the container.

GitHub Actions can publish the same container to GHCR through `.github/workflows/docker-publish.yml`.

## Release Packaging

The project now has a PyPI-oriented `pyproject.toml`, source-distribution manifest, and release workflow.

Build and validate a release locally:

```powershell
python -m pip install -e .[dev]
python -m build
python -m twine check dist/*
```

For GitHub-hosted releases, `.github/workflows/release.yml` builds the wheel and sdist on every `v*` tag and can publish to PyPI through trusted publishing.

Repository settings required for publishing:

- PyPI trusted publishing: in the PyPI project, add this repository workflow as a trusted publisher for `.github/workflows/release.yml` and the `pypi` environment.
- GHCR permissions: in repository settings, keep Actions workflow permissions set to `Read and write permissions` and allow package publish so `.github/workflows/docker-publish.yml` can push `ghcr.io/<owner>/<repo>` tags.

## Accuracy

Benchmark results are now published directly to `ACCURACY.md` from the same JSON artifacts used for regression checks.

Refresh both `benchmarks/results.json` and `ACCURACY.md`:

```powershell
python benchmarks/run.py --offline --accuracy-output ACCURACY.md
```

Use `--offline` when the pinned benchmark repositories already exist under `benchmarks/repos/` and you want a reproducible local rerun without depending on network fetches.

The benchmark corpus now includes local fixture files under `benchmarks/fixtures/css_php_sql/` so CSS, PHP, and SQL parser thresholds can be tightened without relying on large third-party repositories for those languages.

For parser parity validation across multiple languages, a shared template fixture pack lives under `tests/fixtures/cross_language_template/`.

## Parser Roadmap

The current trust gap is concentrated in CSS, PHP, and SQL. The migration recommendation is documented in `PARSER_BACKENDS.md`, including why CSS and PHP should move to Tree-sitter while SQL should move to `sqlglot` instead of another regex layer.

## Automation And Agent Integration

`extract_project_spec` is still CLI-first, but it now also exposes a versioned in-process Python API.

Public API quickstart:

```python
from extract_project_spec import VERSION, build_exposure, build_structure_json, parse_file_report

report = parse_file_report(r"D:\tool\extract_project_spec\app.py")
print(VERSION)
print(report["parser"]["trust_level"])
```

For automation and AI-agent workflows, treat these as the supported integration surfaces:

- **CLI generation**: `python app.py --root ... --output ...`
- **HTTP service**: `python api_server.py --host ... --port ...`
- **HTML viewer output**: `python app.py --root ... --output-html report.html`
- **Machine-friendly graph JSON**: `python app.py --structure-json path/to/structure.json`
- **In-process parsing**: `parse_file_report(abs_path)` and `build_structure_json(...)`
- **Feature exposure analysis**: `build_exposure(root, file_reports, project_name)`

Practical integration rules:

- Use `--root` explicitly for deterministic scans in automation.
- Use `GitignoreFilter(root, root_only=True)` when you intentionally target a nested tool or subproject.
- Treat the generated `## API endpoints` section as **provider endpoints only**. Client-side `fetch()` calls are intentionally excluded so the section reflects the real server/worker contract.
- Prefer `--structure-json` when another tool needs stable graph data instead of scraping Markdown.
- Use `--fail-on-guarded` in automation when low-confidence parser output should block a pipeline.
- Register third-party parsers with `register_parser(...)` instead of editing the core dispatcher dictionaries directly.

If this project later grows an MCP server, the natural tool surface would be:

- `scan_project(root, output)`
- `build_structure_json(root, output)`
- `parse_file_report(path)`
- `walk_project(root)`

For service-style automation that does not want to spawn the CLI repeatedly, the built-in HTTP API is now the preferred transport.

## Plugin Registry

Builtin parsers are now registered declaratively through `register_parser(...)` in `app.py`.

Third-party parser example:

```python
from extract_project_spec import register_parser

register_parser(
	[".toml"],
	"examples.toml_parser",
	{
		"source": "examples/toml_parser.py",
		"family": "data",
		"format_class": "config",
		"format_detail": "toml",
		"parser_mode": "tomllib",
		"trust_level": "high",
		"confidence": 0.91,
		"summary": "Example TOML parser plugin.",
	},
)
```

See `examples/custom_parser_plugin.py` and `examples/toml_parser.py` for a worked example.

## Test Documentation Guidance

The report now extracts docstrings from:

- helper functions in test files
- `describe(...)` suites in Vitest files
- `test.describe(...)` suites in Playwright files

Recommended practice:

- Add JSDoc to reusable test helpers
- Add a one-line JSDoc block above each suite describing the behavior under test
- Do not add docstrings to every individual `it(...)` or `test(...)` case unless there is a strong reason; the test title itself already carries the main scenario name

## Gitignore And Scope Rules

The extractor:

- respects `.gitignore`
- when `--root` is passed explicitly, loads only `.gitignore` files inside that root path
- when `--root` is omitted, starts at the nearest git root and inherits parent `.gitignore` rules down to the scan root
- skips hard-coded tool directories such as `.git`
- does not blindly drop all dot-directories
- keeps files with no extractable definitions visible in the report instead of silently omitting them

## Benchmarking

The `benchmarks/` directory contains:

- `repos.json`: fixed-SHA benchmark repository manifest
- `run.py`: benchmark runner that clones, scans, and aggregates parser hit, miss, and false-positive counts
- `results.json`: latest benchmark summary artifact

Run it with:

```powershell
python benchmarks/run.py
```

The runner compares recall against the previous `benchmarks/results.json` and fails when any parser regresses by `5%` or more.

## Repository Layout

The repository root is the shipped product surface. Exploratory or alternate task-graph designs belong under `design/` so the root stays curated.

Key folders:

- `parsers/`: builtin parser implementations and JS AST helper
- `examples/`: example plugin registrations and sample parser extensions
- `benchmarks/`: external validation scaffold and results
- `design/`: architectural exploration artifacts and alternate task-template variants

## License

This repository is licensed under the MIT License. See `LICENSE`.

## CSV and TSV Files

The CSV parser extracts column headers from the first data row and lists them as `[csv-column]` entries.

If the first line starts with `#`, it is treated as a file-level comment and shown as a `[csv-comment]` entry above the columns.

Supported delimiters are auto-detected: comma (`,`), tab (`\t`), semicolon (`;`), and pipe (`|`).

Example output:

```md
structure from exports/appointments.csv:
    [csv-comment] Appointment export
    [col 1] id
    [col 2] title
    [col 3] date
    [col 4] status
```

Columns are structural entries. They do not carry docstrings and the `«docstring: none»` label is never shown for them.

## Structural vs Code Items

Not every item in the spec can carry a docstring. The extractor distinguishes:

| Category | Examples | Gets `«docstring: none»`? |
|---|---|---|
| Code symbols | functions, classes, methods, constants, `describe` suites | **Yes** — these gaps are worth tracking |
| Structural items | JSON keys, CSS selectors, Markdown headings, HTML sections, YAML keys, CSV columns | **No** — they are data/markup, not code |

This means `Select-String "docstring: none" PROJECT_SPEC.md` returns only real code symbols that are missing documentation, with no noise from CSS or JSON files.

Recommended review loop:

1. Generate or regenerate the report.
2. Add JSDoc to exported functions, classes, helpers, and important test suites.
3. Regenerate the report.
4. Search `PROJECT_SPEC.md` for `docstring: none`.
5. Decide whether each remaining gap is acceptable noise or should be documented.

Useful command:

```powershell
Select-String "docstring: none" PROJECT_SPEC.md
```

## Current Limitations

The displayed docstring is intentionally short. The extractor stores only the first non-tag JSDoc line as the report preview, not the full JSDoc block.

That is a deliberate tradeoff to keep `PROJECT_SPEC.md` readable as an index instead of turning it into full inline API documentation.

Other current limitations:

- **Nested functions are not extracted.** Named `function` declarations indented inside factory functions or closures are intentionally excluded. Only column-0 (top-level) function declarations are shown. Arrow functions and `const fn = function()` assignments are not yet subject to this filter.
- **Class detection is brace-counted.** The JS parser counts opening and closing braces to find class bodies. Deeply nested generics or unusual syntax may confuse it.
- **CSV parser reads only the first 8 KB.** Large files are sniffed but column count is taken from the first row only; no row counts or data previews are generated.
- **Relations are heuristic.** The current relations section focuses on JS/TS imports, Python imports, CSS `@import`, and HTML-linked assets. It is not a full dependency graph.
- **Flow is heuristic.** The flow section is inferred from code-symbol names such as `read`, `build`, `write`, and `render`; it is not full semantic data-flow analysis.
- **HTTP endpoint detection is heuristic.** The API section focuses on declared route providers such as Express-style handlers, raw Node/worker path guards, and Python route decorators. It is not a substitute for a hand-maintained OpenAPI spec.