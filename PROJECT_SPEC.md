# Project Specification: extract_project_spec
Generated: 2026-05-19 22:12
<!-- To update this file, run: python D:\tools\context\extract_project_spec\app.py --root . -->

## Folder structure

.github
.github/workflows
analysis
benchmarks
benchmarks/fixtures
benchmarks/fixtures/css_php_sql
benchmarks/fixtures/css_php_sql/schema
benchmarks/fixtures/css_php_sql/src
benchmarks/fixtures/css_php_sql/styles
cli
docstring
docstring/templates
examples
parsers
reporting
scanner
tests
tests/fixtures
tests/fixtures/cross_language_template
.dockerignore
.github/workflows/docker-publish.yml
.github/workflows/release.yml
.gitignore
__init__.py
ACCURACY.md
analysis/__init__.py
analysis/api_surface.py
analysis/feature_exposure.py
analysis/semantic_graph.py
analysis/utils.py
api_server.py
app.py
benchmarks/expectations.json
benchmarks/fixtures/css_php_sql/schema/init.sql
benchmarks/fixtures/css_php_sql/src/example.php
benchmarks/fixtures/css_php_sql/styles/theme.css
benchmarks/README.md
benchmarks/repos.json
benchmarks/results.json
benchmarks/run.py
cli/__init__.py
cli/runner.py
Dockerfile
docstring/__init__.py
docstring/docstring_checker.py
docstring/standards.yaml
docstring/templates/javascript_template.js
docstring/templates/python_template.py
examples/__init__.py
examples/custom_parser_plugin.py
examples/toml_parser.py
LICENSE
node.tasks.json
openapi.json
package.json
parsers/__init__.py
parsers/css_parser.py
parsers/csv_parser.py
parsers/html_parser.py
parsers/ipynb_parser.py
parsers/java_parser.py
parsers/js_ast_helper.mjs
parsers/js_parser.py
parsers/json_parser.py
parsers/kotlin_parser.py
parsers/md_parser.py
parsers/php_parser.py
parsers/python_parser.py
parsers/sql_parser.py
parsers/yaml_parser.py
pyproject.toml
pytest.ini
README.md
reporting/__init__.py
reporting/html_report.py
reporting/markdown_sections.py
requirements.txt
scanner/__init__.py
scanner/parser_dispatch.py
scanner/registry.py
scanner/report_contracts.py
scanner/report_diagnostics.py
scanner/report_normalize.py
scanner/trust_policy.py
scanner/walker.py
tests/conftest.py
tests/fixtures/cross_language_template/README.md
tests/fixtures/cross_language_template/template.ipynb
tests/fixtures/cross_language_template/template.js
tests/fixtures/cross_language_template/template.kt
tests/fixtures/cross_language_template/template.php
tests/fixtures/cross_language_template/template.py
tests/fixtures/cross_language_template/template.sql
tests/fixtures/cross_language_template/template.ts
tests/fixtures/cross_language_template/TemplateService.java
tests/test_app.py
tests/test_benchmarks.py
tests/test_contracts.py
tests/test_parsers.py
tests/test_property.py
tests/test_snapshots.py

---

## File Structures

structure from .dockerignore:  (no extractable definitions)

structure from .gitignore:  (no extractable definitions)

structure from ACCURACY.md:
    [file-summary] Accuracy
    [trust-moderate] [heading-1] # Accuracy
    [trust-moderate] [heading-2] ## Aggregate parser metrics
    [trust-moderate] [heading-2] ## Repository corpus
    [trust-moderate] [heading-2] ## Thresholds
    [trust-moderate] [heading-2] ## Notes

structure from Dockerfile:  (no extractable definitions)

structure from LICENSE:  (no extractable definitions)

structure from README.md:
    [file-summary] extract_project_spec
    [trust-moderate] [heading-1] # extract_project_spec
    [trust-moderate] [heading-2] ## Output Behavior
    [trust-moderate] [heading-2] ## Official Docstring Format
    [trust-moderate] [heading-2] ## Supported File Types
    [trust-moderate] [heading-2] ## CLI Usage
    [trust-moderate] [heading-2] ## HTTP API
    [trust-moderate] [heading-2] ## Docker
    [trust-moderate] [heading-2] ## Release Packaging
    [trust-moderate] [heading-2] ## Accuracy
    [trust-moderate] [heading-2] ## Parser Roadmap
    [trust-moderate] [heading-2] ## Automation And Agent Integration
    [trust-moderate] [heading-2] ## Plugin Registry
    [trust-moderate] [heading-2] ## Test Documentation Guidance
    [trust-moderate] [heading-2] ## Gitignore And Scope Rules
    [trust-moderate] [heading-2] ## Benchmarking
    [trust-moderate] [heading-2] ## Repository Layout
    [trust-moderate] [heading-2] ## License
    [trust-moderate] [heading-2] ## CSV and TSV Files
    [trust-moderate] [heading-2] ## Structural vs Code Items
    [trust-moderate] [heading-2] ## Current Limitations

structure from __init__.py:
    [file-summary] Public API for extract_project_spec.
    VERSION = ...  «Public package version mirrored by the CLI and HTTP API surface.»

structure from api_server.py:
    [file-summary] Lightweight HTTP API for extract_project_spec. Exposes the scanner over Python's standard-library HTTP server so the project ships a real provider API without adding a heavyweight web framework depend
    SERVICE_VERSION = ...  «Version string exposed by the lightweight HTTP service contract.»
    _ALLOWED_ROOT_ENV = ...  «Version string exposed by the lightweight HTTP service contract.»
    class RouteRegistry  «Register callable handlers for HTTP method and path pairs.»:
        def __init__(self) -> None  «Initialize an empty in-memory route table.»
        def route(self, path: str, methods: Optional[List[str]]) -> Callable[[Callable[..., Dict[str, Any]]], Callable[..., Dict[str, Any]]]  «Register a function for one or more HTTP methods on a path.»
        def resolve(self, method: str, path: str) -> Optional[Callable[..., Dict[str, Any]]]  «Return the registered handler for a method/path pair.»

    class ApiRequestHandler(BaseHTTPRequestHandler)  «HTTP request handler that dispatches JSON routes from the registry.»:
        def do_GET(self) -> None  «Handle GET requests using the registered route table.»
        def do_POST(self) -> None  «Handle POST requests using the registered route table.»
        def do_OPTIONS(self) -> None  «Handle CORS preflight for browser-based local tooling.»
        def _dispatch(self) -> None  «Route one HTTP request, execute handler logic, and serialize JSON errors.»
        def _send_common_headers(self) -> None  «Write shared CORS and JSON response headers for all API responses.»
        def _send_json(self, status: HTTPStatus, payload: Dict[str, Any]) -> None  «Send a JSON payload with the given HTTP status and content-length header.»

    def _normalize_root(root: str) -> str  «Return a normalized absolute project root and validate it exists.»
    def _normalize_file_path(path: str) -> str  «Return a normalized absolute file path and validate it exists.»
    def _allowed_root() -> str  «Return the configured allowlisted API root, or an empty string when unset.»
    def _enforce_allowed_path(abs_path: str) -> None  «Reject paths that escape the configured API allowlist root.»
    def _collect_file_reports(root: str) -> List[FileReport]  «Scan a root directory and return parsed file reports.»
    def _read_json_body(handler: BaseHTTPRequestHandler) -> Any  «Decode the request body as JSON when a payload is present.»
    def _body_object(body: Any) -> Dict[str, Any]  «Return a JSON object body or an empty mapping.»
    def _parse_confidence(value: Any, default: float) -> float  «Parse and clamp a confidence value to the 0.0-1.0 range.»
    def _query_min_confidence(query: Dict[str, List[str]]) -> float  «Return the minimum confidence requested by the query string.»
    def _report_confidence(report: Dict[str, Any]) -> float  «Return the parser confidence associated with a file report.»
    def _filter_report_items(report: Dict[str, Any], minimum: float) -> Dict[str, Any]  «Filter list-valued report fields by confidence when available.»
    def _filter_exposure(exposure: Dict[str, Any], minimum: float) -> Dict[str, Any]  «Filter exposure lists by confidence while preserving structure.»
    def build_service_openapi() -> Dict[str, Any]  «Build the static OpenAPI contract for the stdlib HTTP service.»
    def health_handler(_query: Dict[str, List[str]], _body: Any) -> Dict[str, Any]  «Return a simple JSON health response for container and service checks.»
    def parse_file_handler(_query: Dict[str, List[str]], body: Any) -> Dict[str, Any]  «Parse one file and return its normalized extractor report.»
    def scan_project_handler(_query: Dict[str, List[str]], body: Any) -> Dict[str, Any]  «Scan a root directory and return machine-friendly project outputs.»
    def openapi_handler(_query: Dict[str, List[str]], _body: Any) -> Dict[str, Any]  «Return the OpenAPI contract for the stdlib service layer.»
    def serve_api(host: str, port: int) -> None  «Start the stdlib HTTP API server and block until interrupted.»
    def main() -> None  «Parse CLI arguments and launch the HTTP API server.»

structure from app.py:
    [file-summary] Minimal compatibility facade. The canonical implementation now lives under scanner/, reporting/, cli/, and analysis/. This module intentionally keeps a small surface for backwards compatibility and CL
    class GitignoreFilter(_GitignoreFilterBase)  «Compatibility alias to scanner.walker.GitignoreFilter.»:

    def parse_file_report(abs_path: str) -> FileReport  «Parse one file and return the normalized report plus derived metadata.»
    def main() -> None  «CLI entrypoint delegated to cli.runner.»

structure from node.tasks.json:
    [file-summary] Project task graph for extract_project_spec. Tracks shipped parser/reporting capabilities plus the next semantic graph and OpenAPI development wave.
    [json-key] $schema: "https://json-schema.org/draft/2020-12/schema"
    [json-key] template_type: "project_task_template"
    [json-key] version: "3.0"
    [json-key] description: "Project task graph for extract_project_spec. Tracks shipped ..."
    [json-key] enums: {status, project_status, priority, complexity, dependency_type, +8 more}
    [json-key] project: {name, description, start_date, end_date, status, +13 more}
    [json-key] categories: [6 items]
    [json-key] workers: [3 items]
    [json-key] tasks: [19 items]
    [json-key] required_fields: [14 items]
    [json-key] optional_fields: [32 items]
    [json-key] changelog: [4 items]

structure from openapi.json:
    [json-key] openapi: "3.1.0"
    [json-key] info: {title, version, description}
    [json-key] servers: [1 items]
    [json-key] paths: {/api/health, /api/parse-file, /api/scan, /openapi.json}
    [json-key] components: {schemas}

structure from package.json:
    [file-summary] extract_project_spec - Helper dependency manifest for AST-backed JavaScript and TypeScript parsing in extract_project_spec.
    [json-key] name: "extract_project_spec"
    [json-key] private: true
    [json-key] version: "0.1.0"
    [json-key] description: "Helper dependency manifest for AST-backed JavaScript and Typ..."
    [json-key] license: "MIT"
    [json-key] dependencies: {@babel/parser}

structure from pyproject.toml:  (no extractable definitions)

structure from pytest.ini:  (no extractable definitions)

structure from requirements.txt:  (no extractable definitions)

structure from .github/workflows/docker-publish.yml:
    [file-summary] docker-publish
    [yaml-key] name: "docker-publish"
    [yaml-key] True: {workflow_dispatch, push}
    [yaml-key] permissions: {contents, packages}
    [yaml-key] jobs: {publish}
    [yaml-job] job: publish (6 steps)

structure from .github/workflows/release.yml:
    [file-summary] release
    [yaml-key] name: "release"
    [yaml-key] True: {workflow_dispatch, push}
    [yaml-key] permissions: {contents}
    [yaml-key] jobs: {build, publish-pypi}
    [yaml-job] job: build (11 steps)
    [yaml-job] job: publish-pypi (2 steps)

structure from analysis/__init__.py:
    [file-summary] Analysis helpers for API surface and feature exposure.

structure from analysis/api_surface.py:
    [file-summary] API surface detection for extract_project_spec. Supplements HTTP route detection with MCP tool discovery, CLI entry-point detection, and core-surface suggestions for projects without exposed APIs. Tag
    _PY_MCP_IMPORT_RE = ...  «MCP detection patterns»
    _PY_MCP_TOOL_DECO_RE = ...  «MCP detection patterns»
    _JS_MCP_REQUIRE_RE = ...  «MCP detection patterns»
    _JS_MCP_TOOL_CALL_RE = ...  «MCP detection patterns»
    _PY_ARGPARSE_RE = ...  «CLI detection patterns»
    _PY_CLICK_RE = ...  «CLI detection patterns»
    _PY_TYPER_RE = ...  «CLI detection patterns»
    _PY_MAIN_GUARD_RE = ...  «CLI detection patterns»
    _JS_PROCESS_ARGV_RE = ...  «CLI detection patterns»
    _CODE_EXTS: ...  «Source file extensions considered when scoring API and MCP candidates.»
    _CLI_KIND_LABELS: ...  «Human-readable labels for CLI entry-point kinds detected in source files.»
    def _rel_path_from_report(report: FileReport) -> str  «Return a project-relative POSIX path from a typed file report.»
    def detect_mcp_tools(root: str, file_reports: List[FileReport]) -> List[Dict[str, str]]  «Return MCP tool and MCP import entries found across the project.»
    def detect_cli_entries(root: str, file_reports: List[FileReport]) -> List[Dict[str, str]]  «Return CLI entry-point entries found across the project.»
    def _pick_public_names(callable_defs: List[Dict[str, Any]], limit: int) -> List[str]  «Return up to *limit* callable names, preferring public symbols first.»
    def _is_test_file(rel_posix: str) -> bool  «Return True when a relative path points to a test file.»
    def _is_vendor_or_minified(rel_posix: str) -> bool  «Return True for vendored or minified files that should be skipped.»
    def _is_internal_parser_helper(rel_posix: str) -> bool  «Return True for internal parser-side helper scripts not meant as public API.»
    def _is_benchmark_file(rel_posix: str) -> bool  «Return True for benchmark harness files that should not be suggested as APIs.»
    def identify_core_surface(file_reports: List[FileReport]) -> List[Dict[str, Any]]  «Identify files with high-value callable surface suitable for API/MCP exposure.»
    def format_api_surface(file_reports: List[FileReport], root: str, *, include_mcp: bool) -> List[str]  «Build tagged lines describing the project's API surface.»

structure from analysis/feature_exposure.py:
    [file-summary] Feature exposure detection for extract_project_spec. Scans file_reports to identify: - Data formats a project can produce/consume (JSON, CSV, ICS, NDJSON …) - Connector/adapter patterns (BaseConnector
    _CODE_EXTS: ...  «Source file extensions that participate in feature-exposure heuristics.»
    _JSON_WRITE_RE = ...  «Heuristics for project code that writes specific interchange formats.»
    _CSV_WRITE_RE = ...  «Heuristics for project code that writes specific interchange formats.»
    _ICS_WRITE_RE = ...  «Heuristics for project code that writes specific interchange formats.»
    _NDJSON_WRITE_RE = ...  «Heuristics for project code that writes specific interchange formats.»
    _JSON_READ_RE = ...  «Heuristics for project code that reads specific interchange formats.»
    _CSV_READ_RE = ...  «Heuristics for project code that reads specific interchange formats.»
    _ICS_READ_RE = ...  «Heuristics for project code that reads specific interchange formats.»
    _CONNECTOR_CLASS_RE = ...  «Naming patterns for connector and mapping code worth surfacing in reports.»
    _MAP_FUNCTION_RE = ...  «Naming patterns for connector and mapping code worth surfacing in reports.»
    def _report_confidence(report: Dict[str, Any]) -> float  «Return the parser confidence associated with a file report.»
    def _rel_path(report: FileReport) -> str  «Return a normalized project-relative path from one typed file report.»
    def _item(file_path: str, confidence: float, **extra) -> Dict[str, Any]  «Build a scored exposure item dictionary.»
    def _is_test_file(rel_posix: str) -> bool  «Return True when a relative path points to a test file.»
    def detect_data_formats(root: str, file_reports: List[FileReport]) -> Dict[str, Any]  «Detect data formats a project can produce and consume.»
    def detect_schemas(file_reports: List[FileReport]) -> List[Dict[str, str]]  «Find JSON-schema, OpenAPI, and data template files.»
    def detect_connectors(root: str, file_reports: List[FileReport]) -> List[Dict[str, str]]  «Find connector classes and mapping functions in project code.»
    def detect_http_apis(file_reports: List[FileReport]) -> List[Dict[str, str]]  «Collect all HTTP route APIs already detected by the main extractor.»
    def build_exposure(root: str, file_reports: List[FileReport], project_name: str) -> Dict[str, Any]  «Build a complete feature-exposure report for a single project.»
    def analyze_bridge(exposure_a: Dict[str, Any], exposure_b: Dict[str, Any]) -> Dict[str, Any]  «Compare two exposure reports and identify bridge opportunities.»
    def format_exposure_section(exposure: Dict[str, Any]) -> List[str]  «Format a single project's exposure as tagged lines for PROJECT_SPEC.md.»
    def format_bridge_section(bridge: Dict[str, Any]) -> List[str]  «Format a bridge analysis as tagged lines.»

structure from analysis/semantic_graph.py:
    [file-summary] Canonical semantic graph model for extract_project_spec. Defines the typed intermediate model that separates symbol discovery, relation resolution, and contract generation from rendered Markdown outpu
    _PATH_PARAM_RE = ...  «Path parameter extraction»
    _DEF_KIND_MAP: ...  «Internal constants»
    _STRUCTURAL_DEF_TYPES: ...  «Internal constants»
    _HIGH_CONFIDENCE_TRUST = ...  «Internal constants»
    _MODERATE_CONFIDENCE_TRUST = ...  «Internal constants»
    class NodeKind(str, Enum)  «Canonical node kinds recognized by the semantic graph.»:

    class EdgeKind(str, Enum)  «Typed edge vocabulary for the canonical graph.»:

    class Confidence(str, Enum)  «Confidence grades for graph edges and nodes.»:

    class SemanticNode  «A typed, evidence-bearing node in the canonical semantic graph.»:
        def to_dict(self) -> Dict[str, Any]  «Serialize this node to a JSON-safe dictionary.»

    class SemanticEdge  «A typed, evidence-bearing edge in the canonical semantic graph.»:
        def to_dict(self) -> Dict[str, Any]  «Serialize this edge to a JSON-safe dictionary.»

    class CanonicalEndpoint  «A structured HTTP endpoint extracted from the canonical semantic model.»:
        def operation_id(self) -> str  «Generate an operationId from method and path.»

    class SymbolTable  «Indexes canonical nodes for cross-reference resolution.»:
        def __init__(self) -> None  «Initialize an empty symbol table.»
        def add(self, node: SemanticNode) -> None  «Add a node to the table; silently skips duplicate IDs.»
        def get(self, node_id: str) -> Optional[SemanticNode]  «Return a node by its canonical ID, or None when absent.»
        def contains(self, node_id: str) -> bool  «Return True when the node ID exists in the table.»
        def by_file(self, file_path: str) -> List[SemanticNode]  «Return all nodes declared in a specific file.»
        def all_nodes(self) -> List[SemanticNode]  «Return all indexed nodes in insertion order.»
        def resolve(self, name: str, caller_file: str, kind: Optional[NodeKind]) -> Optional[SemanticNode]  «Resolve a name reference to the most likely internal symbol.»

    class SemanticGraph  «The canonical semantic graph holding all typed nodes and edges.»:
        def __init__(self) -> None  «Initialize an empty semantic graph.»
        def add_node(self, node: SemanticNode) -> None  «Add a node to the graph; silently deduplicates by ID.»
        def add_edge(self, edge: SemanticEdge) -> None  «Add an edge, deduplicating by (source, target, kind).»
        def get_nodes(self) -> List[SemanticNode]  «Return all nodes.»
        def get_edges(self) -> List[SemanticEdge]  «Return all edges.»
        def edges_from(self, node_id: str) -> List[SemanticEdge]  «Return all edges originating from a specific node.»
        def edges_to(self, node_id: str) -> List[SemanticEdge]  «Return all edges pointing to a specific node.»

    def make_node_id(kind: NodeKind, file: str, name: str, parent: str) -> str  «Generate a stable canonical ID for a semantic node.»
    def _extract_path_params(path: str) -> List[str]  «Extract named path parameters from a URL template string.»
    def _iter_reports(file_reports: List[Any]) -> List[Tuple[str, Dict[str, Any]]]  «Return normalized (path, report) tuples from typed or legacy report lists.»
    def _confidence_grade(trust_level: str) -> Confidence  «Map a parser trust level to a graph confidence grade.»
    def build_semantic_graph(file_reports: List[FileReport], root: str) -> 'SemanticGraph'  «Build a canonical semantic graph from collected file reports.»
    def build_structure_json(file_reports: List[FileReport], project_name: str) -> Dict[str, Any]  «Build a graph-display-compatible structure from collected file reports.»
    def build_canonical_endpoints(graph: SemanticGraph) -> List[CanonicalEndpoint]  «Build canonical endpoint records from ROUTE nodes in the semantic graph.»
    def export_graph_json(graph: SemanticGraph, project_name: str) -> Dict[str, Any]  «Export the semantic graph to a JSON-serializable dictionary.»
    def build_openapi_31(graph: SemanticGraph, project_name: str, version: str) -> Dict[str, Any]  «Build an OpenAPI 3.1 document from the canonical semantic graph.»

structure from analysis/utils.py:
    [file-summary] Shared utility helpers for project analysis modules.
    def read_text(abs_path: str) -> str  «Read a source file as UTF-8 text with replacement semantics.»
    def to_posix(path: str) -> str  «Normalize a path string to use forward slashes.»

structure from benchmarks/README.md:
    [file-summary] Benchmarks
    [trust-moderate] [heading-1] # Benchmarks
    [trust-moderate] [heading-2] ## Contents
    [trust-moderate] [heading-2] ## Reproducing a run
    [trust-moderate] [heading-2] ## Interpreting results
    [trust-moderate] [heading-2] ## Adding repositories

structure from benchmarks/expectations.json:
    [json-key] psf/requests: {files}
    [json-key] pallets/flask: {files}
    [json-key] local/css-php-sql-fixtures: {files}
    [json-key] thresholds: {default, python_parser, css_parser, php_parser, sql_parser}
    [json-key] parser_confidence_floors: {python_parser, js_parser}

structure from benchmarks/repos.json:
    [json-key] repos: [3 items]

structure from benchmarks/results.json:
    [json-key] status: "ok"
    [json-key] generated_at: "2026-05-14T17:06:25.005452+00:00"
    [json-key] threshold_percent: 5.0
    [json-key] repos: [3 items]
    [json-key] parsers: {python_parser, css_parser, php_parser, sql_parser}

structure from benchmarks/run.py:
    [file-summary] Benchmark runner for extract_project_spec. Clones fixed-SHA repositories, runs the extractor, and aggregates parser hit, miss, and false-positive counts from a curated expectation file when present.
    ROOT = ...  «Directory that contains the benchmark runner and its committed artifacts.»
    MANIFEST_PATH = ...  «Manifest of benchmark repositories and their pinned SHAs.»
    RESULTS_PATH = ...  «Output JSON containing the last verified aggregate benchmark results.»
    EXPECTATIONS_PATH = ...  «Expected parser hits and threshold configuration for regression checks.»
    REPOS_DIR = ...  «Local clone cache for benchmark repositories.»
    ACCURACY_PATH = ...  «Published markdown summary generated from benchmark results.»
    DEFAULT_THRESHOLD = ...  «Default allowed recall regression percentage versus the previous baseline.»
    def _load_json(path: Path, default: Any) -> Any  «Return parsed JSON from *path* or *default* when the file does not exist.»
    def _run(command: List[str], cwd: Path | None) -> None  «Run a subprocess command and raise on non-zero exit status.»
    def _run_capture(command: List[str], cwd: Path | None) -> str  «Run a subprocess command and return stripped stdout text.»
    def _ref_is_available(repo_path: Path, ref: str) -> bool  «Return True when a Git ref is already present in a local repository.»
    def _ensure_repo(entry: Dict[str, str], offline: bool) -> Path  «Clone or update one benchmark repository and checkout its pinned SHA.»
    def _build_file_reports(repo_path: Path) -> List[FileReport]  «Scan one repository and return normalized file reports.»
    def _score_repo(repo_name: str, reports: List[FileReport], expectations: Dict[str, Any]) -> Dict[str, Dict[str, int]]  «Score one repository by parser hits, misses, and false positives.»
    def _merge_totals(repo_scores: List[Dict[str, Dict[str, int]]]) -> Dict[str, Dict[str, float]]  «Merge per-repo parser counters and compute precision/recall aggregates.»
    def _compare_with_previous(previous: Dict[str, Any], current: Dict[str, Any], threshold_percent: float) -> List[str]  «Return recall regressions that exceed the configured percentage threshold.»
    def _check_thresholds(current: Dict[str, Any], expectations: Dict[str, Any]) -> List[str]  «Validate parser metrics against explicit expectations thresholds.»
    def _results_status(results: Dict[str, Any]) -> str  «Return a high-level status label for one benchmark result set.»
    def _render_accuracy_markdown(results: Dict[str, Any], expectations: Dict[str, Any]) -> str  «Render benchmark results as a publishable Markdown report.»
    def _write_accuracy_report(path: Path, results: Dict[str, Any], expectations: Dict[str, Any]) -> None  «Write the Markdown accuracy report next to the committed JSON results.»
    def main() -> None  «Run benchmark repositories, write aggregated results, and fail on regressions.»

structure from benchmarks/fixtures/css_php_sql/schema/init.sql:
    [file-summary] Canonical users table
    [table] CREATE TABLE analytics.users  «Canonical users table»
    [view] CREATE VIEW active_users  «Active users view»

structure from benchmarks/fixtures/css_php_sql/src/example.php:
    [file-summary] Service that fetches user records.
    const APP_ENV  «docstring: none»
    final class UserService  «Service that fetches user records.»:
        public function fetchById(int $id) : array  «Fetch a user by identifier.»

    function helper_format(string $value) : string  «docstring: none»
    [note] [warning] Tree-sitter PHP backend is unavailable; PHP extraction is running in regex fallback mode.

structure from benchmarks/fixtures/css_php_sql/styles/theme.css:
    [note] [warning] Tree-sitter CSS backend is unavailable; CSS extraction is running in regex fallback mode.
    [section] /* === Theme === */
    [css-variable] --brand-color
    [selector] .button

structure from cli/__init__.py:
    [file-summary] CLI orchestration package.

structure from cli/runner.py:
    [file-summary] CLI orchestration entrypoint for project extraction.
    def run_cli(argv: Optional[List[str]]) -> None  «Parse CLI args, run extraction pipeline, and write requested outputs.»

structure from docstring/__init__.py:
    [file-summary] Docstring quality helpers for extract_project_spec.

structure from docstring/docstring_checker.py:
    [file-summary] Docstring quality checker for extract_project_spec. Validates each parsed definition against the universal standard defined in ``docstring/standards.yaml``. Re-reads source files to inspect full docst
    _SCRIPT_DIR = ...  «Module paths»
    _STANDARDS_PATH = ...  «Module paths»
    _STANDARDS_CANDIDATE_NAMES: ...  «Module paths»
    _CHECKABLE_KINDS: ...  «Symbol kinds eligible for quality checking»
    _EXEMPT_PARAMS: ...  «Parameter names that are always exempt from documentation»
    _JS_EXTS: ...  «JS/TS file extensions»
    def _deep_merge_dict(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]  «Merge two nested standards dictionaries with override precedence.»
    def _discover_standards_paths(target_path: Optional[str]) -> List[str]  «Return standards files in deterministic fallback order.»
    def load_standards(target_path: Optional[str]) -> Dict[str, Any]  «Load docstring quality standards with folder-scoped override support.»
    def _extract_params_from_sig(signature: str) -> List[str]  «Extract non-trivial parameter names from a function signature string.»
    def _get_python_full_docstring(file_path: str, line_no: int) -> str  «Return the complete Python docstring for the definition at line_no.»
    def _get_jsdoc_full_block(file_path: str, line_no: int) -> str  «Return the complete JSDoc / PHPDoc block immediately preceding line_no.»
    def get_full_docstring(file_path: str, line_no: int) -> str  «Return the full docstring for a definition, dispatched by file extension.»
    def _param_is_documented(name: str, full_doc: str, file_ext: str) -> bool  «Return True if param name is explicitly documented in the docstring.»
    def _returns_is_documented(full_doc: str, signature: str, file_ext: str) -> bool  «Return True if the return value is documented or documentation is not required.»
    def check_def(def_entry: Dict[str, Any], abs_path: str, standards: Optional[Dict[str, Any]]) -> Dict[str, Any]  «Check a single parsed definition against the docstring quality standard.»
    def check_file_report(abs_path: str, report: Dict[str, Any], standards: Optional[Dict[str, Any]]) -> Dict[Tuple[str, int], Dict[str, Any]]  «Check all definitions in a file and return a quality map.»
    def format_quality_label(quality: Dict[str, Any], missing_label: str) -> str  «Format a quality dict as a short annotation string for PROJECT_SPEC.md.»
    def _print_summary(root: str) -> None  «Print a docstring quality summary for every code file under root.»

structure from docstring/standards.yaml:
    [file-summary] >
    [yaml-key] version: "1.0"
    [yaml-key] description: "Universal docstring quality standard for extract_p..."
    [yaml-key] levels: {missing, minimal, acceptable, complete}
    [yaml-key] checkable_kinds: [3 items]
    [yaml-key] rules: {python, javascript, php}

structure from docstring/templates/javascript_template.js:
    [file-summary] javascript_template.js ======================= Universal JSDoc template for JavaScript / TypeScript files.
    class ExampleService  «Example class demonstrating JSDoc on a class and its methods.»:
        constructor(name, timeout = 5000)  «Create an ExampleService instance.»
        async execute(items, strict = false)  «Execute the service operation and resolve with a result mapping.»
        reset()  «Reset internal state to defaults.»

    function parseFile(filePath, options = {})  «Parse a file and return an array of definition objects.»
    function buildReport(root, fileReports, projectName)  «Build a complete report from collected file data.»
    function normalise(raw)  «Normalise a raw string for internal processing.»

structure from docstring/templates/python_template.py:
    [file-summary] Universal Python docstring template for extract_project_spec. Shows the preferred @param / @returns style that docstring_checker.py validates against. Copy this pattern into any Python module in the p
    class ExampleClass  «One-line summary of what this class represents.»:
        def __init__(self, name: str, value: int) -> None  «Initialise ExampleClass with a name and an optional integer value.»
        def process(self, items: List[str], strict: bool) -> Dict[str, Any]  «Process a list of items and return a result mapping.»
        def _internal_reset(self) -> None  «Reset internal state to defaults. (Private — summary only is acceptable.)»

    def parse_file(file_path: str) -> List[Dict[str, Any]]  «Parse a file and return a list of definition dicts.»
    def build_report(root: str, file_reports: List[Any], project_name: str) -> Dict[str, Any]  «Build a complete report dict from collected file reports.»
    def _normalise(text: str) -> Optional[str]  «Strip and normalise raw text for internal use.»

structure from examples/__init__.py:
    [file-summary] Example parsers and plugin registration snippets for extract_project_spec.

structure from examples/custom_parser_plugin.py:
    [file-summary] Example plugin registration for a TOML parser.

structure from examples/toml_parser.py:
    [file-summary] Minimal TOML parser example for the extract_project_spec plugin registry.
    def _summarize(value: Any) -> str  «Return a compact structural summary for one TOML value.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a TOML file and emit top-level key entries for the plugin example.»

structure from parsers/__init__.py:
    [file-summary] Builtin parsers for extract_project_spec.

structure from parsers/css_parser.py:
    [file-summary] Extracts named sections (from /* === ... === */ or /* --- ... --- */ banners), CSS custom properties from :root, SCSS mixins/functions, and key top-level selectors from CSS / SCSS / SASS files. Return
    _SECTION_RE = ...  «Section banner comments: /* === Title === */ or /* --- Title --- */ or /* Title */»
    _CSS_VAR_RE = ...  «CSS custom properties (only inside :root or other rule bodies)»
    _ROOT_BLOCK_RE = ...  «:root block»
    _MIXIN_RE = ...  «SCSS @mixin»
    _FUNC_RE = ...  «SCSS @function»
    _INCLUDE_RE = ...  «SCSS @include (for documenting usage of mixins)»
    _TOP_SELECTOR_RE = ...  «Top-level (non-nested) selectors — heuristic: lines NOT starting with spaces/tabs»
    _SKIP_SELECTORS = ...  «Selectors to skip — too generic or are at-rules»
    def capability_status() -> Dict[str, Any]  «Report runtime parser capability and fallback status.»
    def _node_text(content: str, node: Any) -> str  «Return source text covered by one Tree-sitter node.»
    def _walk(node: Any)  «Yield one Tree-sitter node and all descendants.»
    def _parse_with_tree_sitter(content: str) -> List[Dict[str, Any]]  «Parse CSS selectors and variables using Tree-sitter when available.»
    def _lineno(content: str, offset: int) -> int  «Convert a byte offset into a 1-based line number.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a CSS or SCSS file and return structured definition entries.»

structure from parsers/csv_parser.py:
    [file-summary] Extracts column headers from the first data row of CSV, TSV, and similar delimiter-separated value files. Returns list of dicts: name, type, parent, signature, docstring, line type = 'csv-column' Supp
    _SNIFF_BYTES = ...  «Sniff this many bytes to detect the delimiter»
    _MAX_COLUMNS = ...  «Maximum columns to report (guard against malformed files with no delimiter)»
    def _sniff_dialect(sample: str) -> 'csv.Dialect'  «Infer the delimiter dialect for a CSV-like sample string.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a delimited text file and return entries for its columns.»

structure from parsers/html_parser.py:
    [file-summary] Extracts page title, meta tags (description, keywords, author, og:*), headings (h1-h3), and landmark sections from HTML / HTM files using Python's built-in html.parser. Returns list of dicts: name, ty
    _SKIP_META_EXACT: ...  «Meta name prefixes / exact names that are technical noise, not spec content. Uses exact match OR prefix match (name.star»
    _SKIP_META_PREFIXES: ...  «Meta name prefixes / exact names that are technical noise, not spec content. Uses exact match OR prefix match (name.star»
    class _Analyzer(HTMLParser)  «Collect semantic HTML structures while streaming through markup.»:
        def __init__(self) -> None  «Initialize an analyzer with empty capture buffers.»
        def handle_starttag(self, tag: str, attrs: List[Tuple[str, Any]]) -> None  «Capture semantic information for a newly-opened HTML tag.»
        def handle_endtag(self, tag: str) -> None  «Flush captured heading or title text when a tag closes.»
        def handle_data(self, data: str) -> None  «Accumulate text content for the currently captured semantic tag.»

    def _is_noisy_meta(name: str) -> bool  «Return True when a meta tag name is technical noise.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse an HTML file and return semantic structure entries.»

structure from parsers/ipynb_parser.py:
    [file-summary] Extracts structural notebook entries from Jupyter .ipynb files. Returns list of dicts: name, type, parent, signature, docstring, line Types include: notebook-metadata, notebook-code-cell, notebook-mar
    _HEADING_RE = ...  «docstring: none»
    def _summary(text: str) -> str  «Return a short one-line summary from text.»
    def _parse_python_defs(code: str, line: int) -> List[Dict[str, Any]]  «Extract top-level Python symbols from one notebook code cell.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a Jupyter notebook and return normalized structural entries.»

structure from parsers/java_parser.py:
    [file-summary] Extracts package declarations, classes, methods, and constants from Java files. Returns list of dicts: name, type, parent, signature, docstring, line.
    _PACKAGE_RE = ...  «docstring: none»
    _CLASS_RE = ...  «docstring: none»
    _METHOD_RE = ...  «docstring: none»
    _CONST_RE = ...  «docstring: none»
    _JAVADOC_RE = ...  «docstring: none»
    def _lineno(content: str, offset: int) -> int  «Convert character offset into a 1-based line number.»
    def _javadoc_summary(raw: str) -> str  «Return the first narrative sentence from a JavaDoc block body.»
    def _preceding_javadoc(content: str, start: int) -> str  «Return JavaDoc summary for the nearest block immediately above start.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a Java source file and return structural definition entries.»

structure from parsers/js_ast_helper.mjs:
    [file-summary] AST helper for parsers/js_parser.py.
    const _SKIP_CALLEES  «Callee roots to ignore because they are framework/test boilerplate.»
    const _FUNC_NODE_TYPES  «Function-like Babel node types that define local call-graph scope.»
    function clean(value)  «Normalize whitespace and coerce nullish values to an empty string.»
    function slice(node)  «Return the raw source substring covered by an AST node.»
    function lineFor(node)  «Return the 1-based source line for a node, or 0 when unavailable.»
    function nameFor(node)  «Resolve a readable symbol name from identifier-like Babel nodes.»
    function paramsText(params)  «Render parameter nodes as a compact comma-separated signature fragment.»
    function returnTypeText(node)  «Render a compact return-type annotation for TS/Flow function nodes.»
    function docSummary(comments)  «Extract a short summary from the nearest preceding JSDoc block.»
    function calleeLabel(callee)  «Convert a callee AST expression into a dotted call label.»
    function firstStringArg(args)  «Return the first string-like argument value from a call expression.»
    function isFunctionLike(node)  «Return true when the node represents a function-like construct.»
    function functionSignature(node, name)  «Build a function signature string for declarations/expressions.»
    function arrowSignature(name, node)  «Build a signature string for arrow function expressions.»
    function methodSignature(node, name)  «Build a method signature string for class members.»
    function classSignature(node, name)  «Build a signature string for class declarations.»
    function add(entry)  «Add one definition entry if it has not already been emitted.»
    function addCall(entry)  «Add one call-site entry if it has not already been emitted.»
    function walkCalls(node, fnName, depth)  «Recursively walk an AST node and collect call sites under a function scope.»
    function processClass(node, comments)  «Extract class and method entries from a class declaration node.»
    function processVariableDeclaration(node, comments)  «Extract function/constant entries from one variable declaration.»
    function processStatement(node, inheritedComments = [])  «Process one statement node and dispatch to the appropriate extractor.»
    function processExpression(node, comments, fallbackLine)  «Process an expression node and extract test/describe blocks when present.»

structure from parsers/js_parser.py:
    [file-summary] AST-backed JavaScript and TypeScript parser. Uses a small Node.js helper powered by @babel/parser to extract classes, methods, functions, constants, and test blocks from JS/TS source files. Returns li
    _SCRIPT_DIR = ...  «Directory that contains this parser module and the bundled Node helper.»
    _HELPER_PATH = ...  «Absolute path to the Babel-based helper used for JS/TS AST extraction.»
    _PROJECT_ROOT = ...  «Project root used as the Node subprocess working directory.»
    def _run_helper_raw(file_path: str) -> Dict[str, Any]  «Invoke the Babel AST helper and return the parsed ``{defs, calls}`` dict.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a JavaScript or TypeScript file into definition entries.»
    def parse_report(file_path: str) -> Dict[str, Any]  «Parse a JavaScript or TypeScript file and return defs plus call-site data.»

structure from parsers/json_parser.py:
    [file-summary] Extracts top-level keys and structure summary from JSON files. Returns list of dicts: name, type, parent, signature, docstring, line type = 'json-key' | 'json-array'
    def _summarize(value: Any) -> str  «Return a compact one-line description of a JSON value.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a JSON file and return top-level structural entries.»

structure from parsers/kotlin_parser.py:
    [file-summary] Extracts package declarations, classes, functions, and constants from Kotlin files. Returns list of dicts: name, type, parent, signature, docstring, line.
    _PACKAGE_RE = ...  «docstring: none»
    _CLASS_RE = ...  «docstring: none»
    _FUN_RE = ...  «docstring: none»
    _CONST_RE = ...  «docstring: none»
    _KDOC_RE = ...  «docstring: none»
    def _lineno(content: str, offset: int) -> int  «Convert character offset into a 1-based line number.»
    def _kdoc_summary(raw: str) -> str  «Return the first narrative sentence from a KDoc comment body.»
    def _preceding_kdoc(content: str, start: int) -> str  «Return KDoc summary for the nearest block immediately above start.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a Kotlin source file and return structural definition entries.»

structure from parsers/md_parser.py:
    [file-summary] Extracts YAML front-matter fields and ATX/setext heading structure (H1–H4) from Markdown files. Returns list of dicts: name, type, parent, signature, docstring, line type ∈ {'frontmatter', 'heading-1'
    _FRONTMATTER_RE = ...  «Patterns»
    _FM_FIELD_RE = ...  «Patterns»
    _ATX_HEADING_RE = ...  «Patterns»
    _SETEXT_H1_RE = ...  «Patterns»
    _SETEXT_H2_RE = ...  «Patterns»
    _LEVEL_MAP = ...  «Patterns»
    def _lineno(content: str, offset: int) -> int  «Convert a character offset into a 1-based line number.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a Markdown file and return heading and front-matter entries.»

structure from parsers/php_parser.py:
    [file-summary] Extracts classes, interfaces, traits, methods, functions, and constants from PHP source files using regex-based scanning. Recovers PHPDoc blocks (/** ... */) as docstrings. Handles PHP 8 attributes (#
    _PHPDOC_RE = ...  «Compiled patterns»
    _CLASS_HEADER_RE = ...  «Compiled patterns»
    _FUNCTION_RE = ...  «Matches methods AND top-level functions; visibility prefix is the indicator»
    _CONST_DECL_RE = ...  «Matches methods AND top-level functions; visibility prefix is the indicator»
    _DEFINE_RE = ...  «Matches methods AND top-level functions; visibility prefix is the indicator»
    _TS_CLASS_TYPE_MAP = ...  «Matches methods AND top-level functions; visibility prefix is the indicator»
    def capability_status() -> Dict[str, Any]  «Report runtime parser capability and fallback status.»
    def _node_text(content: str, node: Any) -> str  «Return source text covered by one Tree-sitter node.»
    def _node_name(content: str, node: Any) -> str  «Return the canonical name field text for one syntax node.»
    def _compact_signature(signature: str, limit: int) -> str  «Collapse whitespace and trim overly-long signature text.»
    def _walk(node: Any)  «Yield one Tree-sitter node and all descendants.»
    def _lineno(content: str, offset: int) -> int  «Convert a character offset into a 1-based line number.»
    def _phpdoc_summary(raw: str) -> str  «Return the first paragraph before any PHPDoc tag.»
    def _preceding_doc(content: str, start: int) -> str  «Return PHPDoc summary for the /** */ block immediately before *start*.»
    def _build_class_ranges(content: str) -> List[Tuple[str, int, int]]  «Return class body ranges by brace counting.»
    def _class_at(ranges: List[Tuple[str, int, int]], pos: int) -> str  «Return the innermost class name whose block contains *pos*.»
    def _clean_params(params: str) -> str  «Collapse internal whitespace in a PHP parameter list.»
    def _parse_with_tree_sitter(content: str) -> List[Dict[str, Any]]  «Parse PHP symbols using Tree-sitter when available.»
    def _parse_with_regex(content: str) -> List[Dict[str, Any]]  «Parse PHP symbols with the legacy regex implementation.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a PHP file and return structured definition entries.»

structure from parsers/python_parser.py:
    [file-summary] Extracts classes, methods, functions, and constants from Python files using the built-in ast module with full signature support (type annotations, return types). Adapted from the project's example str
    class _CallVisitor(NodeVisitor)  «Collect call sites from within function and method bodies.»:
        def __init__(self) -> None  «Initialize with an empty call list and function name stack.»
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None  «Push function name, recurse, then pop.»
        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None  «Push async function name, recurse, then pop.»
        def visit_Call(self, node: ast.Call) -> None  «Record a call site when inside a named function context.»

    def _fmt_arg(node: ast.arg) -> str  «Render a Python function argument with its annotation when available.»
    def _signature(node: _FuncNode) -> str  «Build a readable Python function signature from an AST node.»
    def _comment_summary(lines: List[str], start_line: int) -> str  «Extract a compact summary from comment lines above a symbol.»
    def _docstring(node: _BodyNode) -> str  «Extract the first paragraph of a Python docstring.»
    def _callee_name_from_expr(node: ast.expr) -> str  «Return a readable dotted name from a call expression target.»
    def _parse_impl(content: str, file_path: str) -> Dict[str, Any]  «Parse Python source and return both definition entries and call sites.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a Python file and return structured definition entries.»
    def parse_report(file_path: str) -> Dict[str, Any]  «Parse a Python file and return definition entries plus call-site data.»

structure from parsers/sql_parser.py:
    [file-summary] Extracts CREATE TABLE, CREATE VIEW, CREATE PROCEDURE, CREATE FUNCTION, and CREATE INDEX statements from SQL files, along with preceding single-line (--) comments that serve as documentation. Returns l
    _PATTERNS: ...  «Patterns»
    def _lineno(content: str, offset: int) -> int  «Convert a character offset into a 1-based line number.»
    def _preceding_comment(content: str, start: int) -> str  «Return the nearest SQL comment lines directly above a statement.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a SQL file and return structural definition entries.»

structure from parsers/yaml_parser.py:
    [file-summary] Extracts top-level keys, GitHub-Actions jobs, and workflow triggers from YAML files (.yml / .yaml). Uses PyYAML when available; falls back to a lightweight regex-based scan so the tool works without a
    _TOP_KEY_RE = ...  «Minimal regex fallback — matches un-indented "key:" lines»
    def _summarize_yaml(value: Any) -> str  «Return a compact one-line description of a YAML value.»
    def _parse_with_pyyaml(file_path: str) -> List[Dict[str, Any]]  «Parse a YAML file with PyYAML and extract top-level structural entries.»
    def _parse_with_regex(file_path: str) -> List[Dict[str, Any]]  «Parse a YAML file with a lightweight top-key regex fallback.»
    def parse(file_path: str) -> List[Dict[str, Any]]  «Parse a YAML file with PyYAML when available, regex otherwise.»

structure from reporting/__init__.py:
    [file-summary] Reporting package for alternate renderers.

structure from reporting/html_report.py:
    [file-summary] HTML report rendering — fully self-contained, no dependency on app.
    def _slugify(text: str) -> str  «Return a stable anchor-friendly slug for headings and file ids.»
    def _html_badge(parser_meta: Dict[str, Any]) -> str  «Render a trust badge for the HTML report.»
    def _trust_badge_prefix(parser_meta: Dict[str, Any]) -> str  «Return an inline trust badge prefix for non-high-confidence parsers.»
    def render_html_report(bundle: SectionBundle) -> str  «Render a self-contained HTML report for structure, trust, relations, and flow.»

structure from reporting/markdown_sections.py:
    [file-summary] Markdown section builders extracted from app orchestrator.
    _CORE_PUBLIC_FILE_HINTS: ...  «Canonical core public file hints used by the project focus formatter.»
    _SUPPORTING_ROOT_HINTS: ...  «Supporting root-level directory hints used by the project focus formatter.»
    _AUDIT_SKIP_PREFIXES: ...  «Fixture files validate parser behavior and should not affect documentation coverage KPIs.»
    class FileSectionOptions  «High-level knobs for formatting one file structure block.»:

    def _resolve_threshold(fail_threshold: Optional[float]) -> float  «Resolve fail-on-guarded threshold from explicit arg or registry default.»
    def _resolve_docstring_quality_formatter(has_docstring_checker: Optional[bool], format_quality_label: Optional[Callable[[Dict[str, Any], str], str]]) -> Tuple[bool, Optional[Callable[[Dict[str, Any], str], str]]]  «Resolve docstring checker availability and quality label formatter.»
    def _resolve_code_doc_types(code_doc_types: Optional[FrozenSet[str]]) -> FrozenSet[str]  «Resolve code extensions where missing file-level docs are noteworthy.»
    def _resolve_structural_item_types(structural_item_types: Optional[FrozenSet[str]]) -> FrozenSet[str]  «Resolve structural item kinds that should not require docstrings.»
    def _as_dict(value: Any) -> Dict[str, Any]  «Return a dictionary view for dynamic report payload values.»
    def _as_defs_list(value: Any) -> List[Dict[str, Any]]  «Return a list of definition-like dictionary items.»
    def _iter_file_reports(file_reports: List[Any]) -> List[Tuple[str, Dict[str, Any]]]  «Return (rel_path, report) tuples from typed or legacy file-report lists.»
    def _is_audit_exempt(rel_path: str) -> bool  «Return True when a file path should be excluded from docstring auditing.»
    def _fmt_doc(doc: str, missing_label: str, quality_label: str) -> str  «Return a truncated single-line annotation for a symbol docstring.»
    def _trust_badge_prefix(parser_meta: Dict[str, Any], fail_on_guarded_threshold: float) -> str  «Return an inline trust badge prefix for non-high-confidence parsers.»
    def trust_badge_prefix(parser_meta: Dict[str, Any], *, fail_threshold: Optional[float]) -> str  «Return an inline trust badge prefix based on current runtime trust policy.»
    def format_file_section(rel_path: str, defs_or_report: Any, *, options: Optional[FileSectionOptions]) -> List[str]  «Render the file-structure block for one parsed file.»
    def format_parser_trust_section(file_reports: List[FileReport]) -> List[str]  «Render parser trust, diagnostics posture, and roadmap notes.»
    def format_benchmarks_section(root: str) -> List[str]  «Render a benchmark summary section when benchmark artifacts are available.»
    def format_project_tasks_section(root: str) -> List[str]  «Render a compact summary of node.tasks.json when present.»
    def format_docstring_audit_section(file_reports: List[FileReport], *, structural_item_types: Optional[FrozenSet[str]]) -> List[str]  «Render a concise docstring coverage section for PROJECT_SPEC.md.»
    def format_missing_docs_section(file_reports: List[FileReport], *, missing_label: str, structural_item_types: Optional[FrozenSet[str]]) -> List[str]  «Render a compact audit file for symbols with no docstring.»
    def format_relations_section(file_reports: List[FileReport]) -> List[str]  «Render the project-wide relations section.»
    def format_flow_section(file_reports: List[FileReport]) -> List[str]  «Render the project-wide flow section.»
    def collect_api_methods(file_reports: List[FileReport]) -> Dict[str, Set[str]]  «Collect HTTP methods grouped by API path across all file reports.»
    def build_report_index(file_reports: List[FileReport]) -> Dict[str, Dict[str, Any]]  «Build a lookup map from POSIX relative path to report dict.»
    def summarize_core_file_hint(report: Dict[str, Any], fallback: str) -> str  «Return the best summary text for a suggested core file.»
    def format_project_focus_section(file_reports: List[FileReport], *, supporting_root_hints: Tuple[Tuple[str, str], ...], core_public_file_hints: Tuple[Tuple[str, str], ...]) -> List[str]  «Render the optional project-focus section for public web apps.»
    def format_api_context(file_reports: List[FileReport]) -> List[str]  «Render contextual API posture notes inferred from the scanned project.»
    def format_api_section(file_reports: List[FileReport], *, root: str, include_mcp: bool) -> List[str]  «Render the full API section including context and detected endpoints.»

structure from scanner/__init__.py:
    [file-summary] Scanner package for walking and parser dispatch.

structure from scanner/parser_dispatch.py:
    [file-summary] Thin parser dispatch layer — parse_file_report and parse_file only.
    _TEMPLATE_PATH_RE = ...  «Path classification hints»
    _SCHEMA_PATH_RE = ...  «Path classification hints»
    _TASK_METADATA_PATH_RE = ...  «Path classification hints»
    _MAX_FILE_BYTES = ...  «Path classification hints»
    def _get_parser(module_name: str) -> Optional[Any]  «Import and cache a parser module by name.»
    def _parser_spec_metadata(module_name: str) -> Dict[str, Any]  «Return parser registry metadata for a parser module.»
    def _classify_file(abs_path: str, module_name: str) -> Dict[str, Any]  «Classify a file into parser family and graph subgroup metadata.»
    def _collect_parser_diagnostics(abs_path: str, parser_meta: Dict[str, Any], defs: List[Dict[str, Any]], content: Optional[str]) -> List[Dict[str, str]]  «Collect explicit parse diagnostics for formats with silent fallbacks.»
    def parse_file_report(abs_path: str) -> FileReport  «Parse one file and return the normalized report plus derived metadata.»
    def parse_file(abs_path: str) -> List[Dict[str, Any]]  «Parse one file and return only extracted definition entries.»

structure from scanner/registry.py:
    [file-summary] Parser registry and runtime-facing scanner accessors.
    _SCRIPT_DIR = ...  «Resolve project-local parser/analysis module paths.»
    _PARSERS_DIR = ...  «Resolve project-local parser/analysis module paths.»
    _ANALYSIS_DIR = ...  «Resolve project-local parser/analysis module paths.»
    _EXT_MAP: ...  «Maps file extensions to parser module names for dispatch.»
    _PARSER_SPECS: ...  «Static metadata keyed by parser module name from the declarative registry.»
    _PARSER_CACHE: ...  «In-process cache of imported parser modules keyed by module name.»
    _STRUCTURAL_ITEM_TYPES: ...  «Item types representing structural or non-code entities that cannot carry docstrings.»
    _CODE_DOC_TYPES: ...  «File extensions for which a missing module-level docstring is noteworthy.»
    _PROJECT_DOCS_BASENAME = ...  «Companion audit filename for the missing-docstring report.»
    _FAIL_ON_GUARDED_THRESHOLD: ...  «Minimum parser confidence required when --fail-on-guarded is active.»
    def register_parser(extensions: List[str], module_name: str, spec: Dict[str, Any]) -> None  «Register a parser module and the file extensions it handles.»
    def has_docstring_checker() -> bool  «Return whether the optional docstring checker module is available.»
    def docstring_checker_module() -> Any  «Return the imported docstring checker module, or None when unavailable.»
    def code_doc_types() -> FrozenSet[str]  «Return code file extensions where missing module docstrings are noteworthy.»
    def structural_item_types() -> FrozenSet[str]  «Return item types treated as structural/non-docstring-bearing entries.»
    def fail_on_guarded_threshold() -> float  «Return the minimum confidence threshold used by fail-on-guarded checks.»
    def parser_specs() -> Dict[str, Dict[str, Any]]  «Return a shallow copy of parser registry metadata keyed by module name.»
    def ext_map_ref() -> Dict[str, str]  «Return the live extension-to-parser registry mapping.»
    def parser_specs_ref() -> Dict[str, Dict[str, Any]]  «Return the live parser spec registry mapping.»
    def parser_cache_ref() -> Dict[str, Any]  «Return the live parser import cache mapping.»
    def script_dir() -> str  «Return the project script directory used for runtime-relative lookups.»
    def project_docs_basename() -> str  «Return the default missing-docs companion filename.»
    def _get_parser(module_name: str) -> Optional[Any]  «Import and cache a parser module by name.»
    def get_parser(module_name: str) -> Optional[Any]  «Public wrapper for parser module loading and cache access.»
    def _parser_spec_metadata(module_name: str) -> Dict[str, Any]  «Return parser registry metadata for a parser module.»
    def parser_spec_metadata(module_name: str) -> Dict[str, Any]  «Return parser metadata for one parser module with runtime adjustments.»
    def parser_spec_metadata_internal(module_name: str) -> Dict[str, Any]  «Public wrapper exposing internal enriched parser metadata.»

structure from scanner/report_contracts.py:
    [file-summary] Shared runtime contracts for normalized parser reports.
    class DefEntry(TypedDict)  «One normalized definition entry emitted by a parser.»:

    class RelationEntry(TypedDict)  «One import/asset relation extracted from a file.»:

    class FlowEntry(TypedDict)  «One inferred flow stage and its representative symbols.»:

    class ApiEntry(TypedDict)  «One detected API endpoint entry.»:

    class CallEntry(TypedDict)  «One parser-emitted call-site entry.»:

    class DiagnosticEntry(TypedDict)  «One surfaced parser diagnostic message.»:

    class CompletenessEntry(TypedDict)  «Completeness gate result for one parsed file.»:

    class ParserMeta(TypedDict)  «Parser metadata attached to a normalized file report.»:

    class FileReport(TypedDict)  «Canonical normalized payload returned by parse_file_report.»:

    class SectionBundle  «Pre-assembled rendering payload passed to all report renderers.»:

    def empty_file_report() -> FileReport  «Return an empty normalized file report payload.»
    def as_file_report(value: Dict[str, Any]) -> FileReport  «Return a typed view over an already-normalized report dictionary.»

structure from scanner/report_diagnostics.py:
    [file-summary] Diagnostics and completeness helpers for normalized parser reports.
    def make_diagnostic(level: str, code: str, message: str) -> Dict[str, str]  «Build a normalized parser diagnostic record.»
    def diagnostic_note_defs(diagnostics: List[Dict[str, str]]) -> List[Dict[str, Any]]  «Convert diagnostics into note entries for visible file-structure output.»
    def evaluate_completeness(abs_path: str, parser_meta: Dict[str, Any], defs: List[Dict[str, Any]], diagnostics: List[Dict[str, str]]) -> Dict[str, Any]  «Evaluate completeness gates for major structured format classes.»

structure from scanner/report_normalize.py:
    [file-summary] Normalization and enrichment helpers for per-file parser reports.
    _TEMPLATE_PATH_RE = ...  «Path hint for template-like files and directories.»
    _SCHEMA_PATH_RE = ...  «Path hint for schema-like files and directories.»
    _TASK_METADATA_PATH_RE = ...  «Path hint for task metadata files and directories.»
    _LEADING_DOCBLOCK_RE = ...  «Matches a leading JS/TS docblock used as file summary evidence.»
    _LEADING_PHPDOC_RE = ...  «Matches a leading PHP docblock used as file summary evidence.»
    _LEADING_CSS_COMMENT_RE = ...  «Matches a leading CSS comment used as file summary evidence.»
    _LEADING_SQL_COMMENT_RE = ...  «Matches a short leading SQL comment banner used as file summary evidence.»
    _CSV_COMMENT_RE = ...  «Matches a top-of-file CSV comment used as file summary evidence.»
    _JS_IMPORT_RE = ...  «Matches ES module import statements for relation extraction.»
    _JS_EXPORT_FROM_RE = ...  «Matches re-export statements with from-clause targets.»
    _JS_REQUIRE_RE = ...  «Matches CommonJS require() dependency targets.»
    _CSS_IMPORT_RE = ...  «Matches CSS @import targets including url() variant.»
    _PHP_USE_RE = ...  «Matches PHP namespace use-import statements (use Foo\Bar; / use Foo\Bar as Baz;).»
    _PHP_REQUIRE_RE = ...  «Matches PHP require/include file-dependency statements.»
    _JVM_IMPORT_RE = ...  «Matches Java and Kotlin import statements.»
    _HTML_ASSET_RE = ...  «Matches HTML script/link/img asset references by src or href.»
    _YAML_SUMMARY_RE = ...  «Matches YAML summary-like fields for one-line file description extraction.»
    _JS_EXPRESS_ROUTE_RE = ...  «Matches Express/Koa route provider calls with method and path.»
    _JS_PATH_GUARD_RE = ...  «Matches raw pathname/path guards that indicate an HTTP endpoint.»
    _JS_REQUEST_METHOD_RE = ...  «Matches explicit HTTP method guards inside JS request handlers.»
    _PY_ROUTE_RE = ...  «Matches Python decorated route providers such as Flask/FastAPI style.»
    _FLOW_STAGE_RULES: ...  «Keyword groups used to infer high-level flow stages from symbol names.»
    def compact_text(text: str, limit: int) -> str  «Collapse whitespace and truncate text to a fixed character limit.»
    def normalize_file_summary_text(text: str) -> str  «Normalize a module docstring so it becomes a clean file summary.»
    def docblock_summary(raw: str) -> str  «Extract the first narrative paragraph from a block comment body.»
    def normalize_summary_from_mapping(data: Any) -> str  «Build a one-line summary from common mapping keys.»
    def read_text_file(abs_path: str) -> str  «Read a text file as UTF-8 with replacement semantics.»
    def first_def(defs: List[Dict[str, Any]], types: Set[str]) -> Optional[Dict[str, Any]]  «Return the first parsed definition whose type matches a given set.»
    def extract_python_module_docstring(content: str) -> str  «Extract a module docstring from Python source without building a full AST.»
    def extract_file_summary(abs_path: str, defs: List[Dict[str, Any]], content: Optional[str]) -> str  «Infer a short file summary from content and parsed definitions.»
    def dedupe_named_entries(entries: List[Dict[str, str]]) -> List[Dict[str, str]]  «Deduplicate relation-like entries while preserving order.»
    def extract_relations(abs_path: str, content: Optional[str]) -> List[Dict[str, str]]  «Extract import and asset relations declared within a file.»
    def looks_like_http_endpoint(path_value: str) -> bool  «Return True when a path string looks like a documented HTTP endpoint.»
    def extract_braced_block(content: str, open_brace_index: int) -> str  «Return a balanced brace-delimited block from source text.»
    def extract_js_guarded_routes(content: str) -> List[Dict[str, str]]  «Extract raw Node or worker routes guarded by path and method checks.»
    def string_values_from_ast(node: ast.AST) -> List[str]  «Return string literal values from a simple AST node shape.»
    def extract_python_decorated_routes(content: str) -> List[Dict[str, str]]  «Extract Python HTTP routes from decorator calls using the AST.»
    def is_test_rel_path(rel_path: str) -> bool  «Return True when a project-relative path points to a test file.»
    def extract_apis(abs_path: str, content: Optional[str]) -> List[Dict[str, str]]  «Detect provider-defined HTTP endpoints declared in a file.»
    def infer_flow(defs: List[Dict[str, Any]]) -> List[Dict[str, Any]]  «Infer high-level flow stages from parsed symbol names.»
    def normalize_report(abs_path: str, raw: Any) -> FileReport  «Normalize parser output into the standard per-file report shape.»

structure from scanner/trust_policy.py:
    [file-summary] Centralized parser trust and capability policy helpers.
    FAIL_ON_GUARDED_THRESHOLD: ...  «Minimum parser confidence required when --fail-on-guarded is enabled.»
    def _confidence_to_trust(confidence: float) -> str  «Derive a trust level label from a measured confidence score.»
    def load_benchmark_confidence(script_dir: str) -> Dict[str, float]  «Load parser confidence values derived from benchmark precision/recall.»
    def load_confidence_floors(script_dir: str) -> Dict[str, float]  «Load optional parser confidence floors from benchmark expectations.»
    def parser_capability_status(parser_module: Any) -> Dict[str, Any]  «Return normalized parser capability status for reporting and diagnostics.»
    def enrich_parser_metadata(module_name: str, base_meta: Dict[str, Any], script_dir: str, parser_module: Any) -> Dict[str, Any]  «Apply centralized confidence and capability policy to parser metadata.»

structure from scanner/walker.py:
    [file-summary] Filesystem walking and .gitignore filtering helpers.
    _ALWAYS_SKIP_FILES: ...  «Files always excluded regardless of .gitignore (lock files, generated artifacts).»
    _ALWAYS_SKIP_DIRS: ...  «Directories always excluded regardless of .gitignore.»
    class GitignoreFilter  «Minimal .gitignore semantics using fnmatch (no external deps).»:
        def __init__(self, root: str, root_only: bool) -> None  «Initialize a gitignore filter scoped to a project root.»
        def _load_cascade(self, from_dir: str, to_dir: str) -> None  «Load .gitignore files from one directory down to another.»
        def maybe_load(self, directory: str) -> None  «Load a directory-local .gitignore file if not already seen.»
        def _load(self, directory: str) -> None  «Load ignore rules from one directory-level .gitignore file.»
        def _matches_rule(self, abs_path: str, pattern: str, base: str, dir_only: bool, is_dir: bool) -> bool  «Return True when a concrete path matches one ignore rule.»
        def is_ignored(self, abs_path: str) -> bool  «Return True when a path should be excluded by loaded ignore rules.»

    def _find_git_root(start_dir: str) -> str | None  «Walk upward from a directory to find the nearest Git root.»
    def find_git_root(start_dir: str) -> str | None  «Walk upward from a directory to find the nearest Git root.»
    def walk_project(root: str, gi: GitignoreFilter) -> List[Tuple[str, str]]  «Walk a project tree and collect all non-ignored files.»
    def _default_project_root() -> str  «Pick a sensible default root for the current working directory.»
    def default_project_root() -> str  «Pick a sensible default root for the current working directory.»
    def _build_flat_listing(root: str, gi: GitignoreFilter, output_path: Optional[str]) -> List[str]  «Return a flat sorted listing of directories and files under a root.»
    def build_flat_listing(root: str, gi: GitignoreFilter, output_path: Optional[str]) -> List[str]  «Return a flat sorted listing of directories and files under a root.»
    def _build_folder_structure_lines(root: str, gi: GitignoreFilter, output_path: Optional[str]) -> List[str]  «Return the rendered folder structure listing using relative paths.»
    def build_folder_structure_lines(root: str, gi: GitignoreFilter, output_path: Optional[str]) -> List[str]  «Return the rendered folder structure listing using relative paths.»
    def _build_tree(directory: str, gi: GitignoreFilter, prefix: str, depth: int, max_depth: int) -> List[str]  «Build a printable tree representation for a directory hierarchy.»
    def build_tree(directory: str, gi: GitignoreFilter, prefix: str, depth: int, max_depth: int) -> List[str]  «Build a printable tree representation for a directory hierarchy.»

structure from tests/conftest.py:
    [file-summary] Shared pytest fixtures for the extract_project_spec test suite. Fixtures -------- repo_root Absolute path to the web-github-task-manager repo root. extractor_root Absolute path to tools/extract_projec
    _TEST_DIR = ...  «Canonical project paths»
    _EXTRACTOR_ROOT = ...  «Canonical project paths»
    _PARENT_DIR = ...  «Canonical project paths»
    _REPO_ROOT = ...  «Git root for the sibling main repository when the wider workspace is available.»
    def repo_root() -> str  «Return the absolute path to the main repository root.»
    def extractor_root() -> str  «Return the absolute path to the extractor project root.»
    def gi_repo(repo_root: str) -> GitignoreFilter  «Return a GitignoreFilter configured for the main repository.»
    def gi_extractor(extractor_root: str) -> GitignoreFilter  «Return a GitignoreFilter scoped to the extractor project.»
    def tmp_dir(tmp_path)  «Return a string alias for the per-test temporary directory.»
    def make_js_file(tmp_path) -> Callable[[str, str], str]  «Return a factory that writes a JavaScript file inside the temp directory.»
    def make_py_file(tmp_path) -> Callable[[str, str], str]  «Return a factory that writes a Python file inside the temp directory.»

structure from tests/test_app.py:
    [file-summary] Integration and end-to-end tests for the main extractor application module.
    _TEST_DIR = ...  «Paths to the two real projects used for integration validation. Derived from this test file's own location so they work »
    _EXTRACTOR_ROOT = ...  «Paths to the two real projects used for integration validation. Derived from this test file's own location so they work »
    _REPO_ROOT = ...  «Paths to the two real projects used for integration validation. Derived from this test file's own location so they work »
    _HAS_MAIN_REPO = ...  «Paths to the two real projects used for integration validation. Derived from this test file's own location so they work »
    class AppIntegrationTests(TestCase)  «Integration tests for parser dispatch and local formatting helpers.»:
        def test_parse_file_imports_python_parser_from_parsers_subfolder(self)  «Verify Python files are dispatched to the bundled Python parser.»
        def test_parse_file_imports_css_parser_and_extracts_selectors(self)  «Verify CSS files are dispatched to the CSS parser and yield structure entries.»
        def test_build_flat_listing_includes_directories_and_files(self)  «Verify the flat listing includes both discovered directories and files.»
        def test_build_folder_structure_lines_use_relative_paths(self)  «Verify the rendered folder-structure lines use root-relative paths.»
        def test_parse_file_report_adds_file_summary_relations_and_flow(self)  «Verify parse_file_report fills summary, relations, and flow metadata.»
        def test_parse_file_report_surfaces_json_diagnostics_and_parser_trust(self)  «Verify malformed structured files surface diagnostics and parser metadata.»
        def test_parse_file_report_does_not_mark_code_examples_partial(self)  «Verify code files under examples/templates are not flagged partial by template gates.»
        def test_parse_file_report_detects_python_route_registry_endpoints(self)  «Verify decorator-based Python routes are surfaced as provider endpoints.»
        def test_docstring_checker_load_standards_merges_folder_scoped_overrides(self)  «Verify folder-scoped standards override the baseline in nearest-first order.»
        def test_registry_docstring_checker_lazy_imports_once_when_missing(self)  «Verify optional docstring checker import happens lazily and is cached when unavailable.»
        def test_parse_file_report_strips_python_docstring_banner_lines(self)  «Verify Python module summaries drop filename banner lines from docstrings.»
        def test_format_file_section_renders_file_summary(self)  «Verify file sections render an inferred file-summary line when present.»
        def test_format_missing_docs_section_lists_missing_symbols(self)  «Verify the missing-docs audit output includes only symbols without docstrings.»
        def test_gitignore_filter_can_limit_rules_to_requested_root(self)  «Verify root-only gitignore loading ignores parent rules outside the target root.»
        def test_public_api_exports_versioned_surface(self)  «Verify the public package surface exports the documented API.»
        def test_register_parser_supports_custom_toml_plugin(self)  «Verify third-party parsers can register without editing core dicts directly.»
        def test_fail_on_guarded_cli_returns_non_zero(self)  «Verify --fail-on-guarded exits non-zero for low-confidence parser outputs.»
        def test_output_html_writes_self_contained_report(self)  «Verify --output-html emits a self-contained HTML report with anchors and trust badges.»
        def test_run_cli_assembles_single_section_bundle(self)  «Verify run_cli constructs exactly one SectionBundle and passes it to render_html_report.»
        def test_api_server_health_endpoint(self)  «Verify the stdlib API server responds on its health endpoint.»
        def test_api_server_scan_endpoint_returns_structure(self)  «Verify the stdlib API scan endpoint returns a structure payload.»
        def test_api_server_scan_endpoint_rejects_roots_outside_allowlist(self)  «Verify API scan returns 403 when root escapes configured allowlist.»
        def test_format_parser_trust_section_lists_unsupported_extensions(self)  «Verify parser trust section includes unsupported extension breakdown and sample paths.»
        def test_service_openapi_matches_committed_contract(self)  «Verify build_service_openapi() output matches the committed openapi.json with no drift.»
        def test_cli_list_unsupported_prints_paths(self)  «Verify --list-unsupported prints unsupported files discovered during scan.»

    class RealProjectIntegrationTests(TestCase)  «End-to-end integration tests against the real workspace projects.»:
        def setUp(self)  «Skip sibling-repository integration tests when only the extractor workspace is available.»
        def test_main_repo_walk_indexes_substantial_file_count(self)  «walk_project on the repo root should return many files.»
        def test_main_repo_flat_listing_contains_known_files(self)  «The flat listing for the repo root includes key project files.»
        def test_main_repo_server_js_relations_detect_requires(self)  «parse_file_report on server.js detects the CommonJS require() calls.»
        def test_main_repo_server_js_flow_has_input_and_state_stages(self)  «server.js has read* functions (input) and write* functions (state).»
        def test_main_repo_task_database_js_has_known_function(self)  «parse_file_report on task-database.js finds inferProjectIdFromTasksFile.»
        def test_extractor_root_only_walk_finds_app_py(self)  «walk_project with root_only=True finds app.py despite parent .gitignore.»
        def test_extractor_app_py_relations_include_module_boundary_imports(self)  «parse_file_report on app.py detects imports that reflect module boundaries.»
        def test_extractor_app_py_flow_has_transform_stage(self)  «app.py should only expose transform-oriented compatibility wrappers.»
        def test_extractor_parent_gitignore_blocks_without_root_only(self)  «Without root_only=True the parent .gitignore blocks the extractor directory.»
        def test_extractor_root_only_does_not_block_app_py(self)  «With root_only=True the parent .gitignore rule is ignored so app.py is accessible.»
        def test_spec_generation_for_extractor_emits_all_four_sections(self)  «Full spec generation for the extractor project produces all four sections.»
        def test_cli_generated_spec_for_extractor_contains_app_and_core_sections(self)  «CLI-generated spec for the extractor root should include app.py and all major sections.»
        def test_section_formatters_render_fallback_text_when_empty(self)  «Section formatters should still emit section headers when no data is detected.»
        def test_spec_generation_for_main_repo_writes_valid_markdown(self)  «Spec generated for the main repo contains expected Markdown headers.»
        def test_build_structure_json_for_extractor_produces_valid_graph(self)  «build_structure_json returns career-schema-compatible output.»
        def test_build_structure_json_flow_only_callable_types(self)  «After the flow fix, constants must not appear as flow signals.»
        def test_format_file_section_shows_missing_file_docstring(self)  «A code file without a module docstring should emit the missing-docstring label.»
        def test_parse_file_report_detects_api_endpoints(self)  «Express-style routes in a JS file are extracted as provider endpoints.»
        def test_parse_file_report_detects_raw_node_route_methods(self)  «Raw Node route guards infer concrete HTTP methods for a single path.»
        def test_parse_file_report_ignores_js_fetch_calls_for_api_endpoints(self)  «Client fetch() calls are not rendered as provider endpoints.»


structure from tests/test_benchmarks.py:
    [file-summary] Tests for benchmark result publication helpers.
    class BenchmarkRunnerTests(TestCase)  «Unit tests for benchmark markdown publication helpers.»:
        def test_render_accuracy_markdown_includes_core_sections(self) -> None  «Verify the markdown renderer emits the aggregate and corpus tables.»
        def test_write_accuracy_report_persists_markdown_file(self) -> None  «Verify the accuracy writer creates the requested markdown file.»
        def test_score_repo_only_counts_curated_expectation_paths(self) -> None  «Verify uncurated files do not inflate false positives in benchmark scoring.»


structure from tests/test_contracts.py:
    [file-summary] Contract tests using Pydantic v2 models. Each model precisely defines what ``parse_file_report()`` must always return. A schema mismatch raises a ``ValidationError`` immediately, catching silent struc
    _VALID_STAGES = ...  «Valid stage names that _infer_flow may produce»
    _VALID_RELATION_KINDS = ...  «Valid relation kinds that _extract_relations may produce»
    class DefEntry(BaseModel)  «Schema contract for one parsed definition entry.»:
        def line_non_negative(cls, v: int) -> int  «Validate that parsed line numbers are never negative.»

    class RelationEntry(BaseModel)  «Schema contract for one extracted relation entry.»:
        def kind_is_known(cls, v: str) -> str  «Validate that a relation kind is part of the supported set.»
        def target_non_empty(cls, v: str) -> str  «Validate that a relation target string is not blank.»

    class FlowItem(BaseModel)  «Schema contract for one inferred flow-stage entry.»:
        def stage_is_valid(cls, v: str) -> str  «Validate that a flow stage name is one of the supported values.»
        def signals_non_empty(cls, v: List[str]) -> List[str]  «Validate that a flow item contains at least one signal name.»

    class ApiEntry(BaseModel)  «Schema contract for one detected API route entry.»:
        def method_non_empty(cls, v: str) -> str  «Validate that an API method string is present.»
        def path_is_http_path(cls, v: str) -> str  «Validate that an API path looks like an HTTP route.»

    class CallEntry(BaseModel)  «Schema contract for one call-site entry emitted by a parser.»:

    class FileReport(BaseModel)  «Schema contract for the full parse_file_report output payload.»:

    class TestSectionBundleContract  «SectionBundle should carry the canonical renderer payload shape.»:
        def test_section_bundle_accepts_required_fields(self) -> None  «Verify SectionBundle stores mandatory fields for renderers.»

    class TestReportSchema  «parse_file_report() output must always conform to FileReport.»:
        def test_js_file_with_jsdoc_and_import(self, make_js_file)  «Verify a small JSDoc module validates and preserves import metadata.»
        def test_py_file_with_docstring_and_imports(self, make_py_file)  «Verify a small Python module validates and preserves imports and flow.»
        def test_js_file_with_no_content_returns_empty_report(self, make_js_file)  «Verify an empty JavaScript file yields an empty validated report.»
        def test_real_server_js_conforms_to_schema(self, repo_root)  «Verify the real server.js file conforms to the FileReport contract.»
        def test_real_app_py_conforms_to_schema(self, extractor_root)  «Verify the extractor app.py file conforms to the FileReport contract.»
        def test_unknown_extension_returns_empty_report(self, tmp_path)  «Verify unknown file extensions still validate as empty reports.»

    class TestSectionSchemas  «Section formatters must return list[str].»:
        def _build_file_reports(self, extractor_root)  «Build parsed file reports for the extractor project fixture.»
        def test_relations_section_is_list_of_strings(self, extractor_root)  «Verify the relations formatter returns a list of strings.»
        def test_relations_section_starts_with_header(self, extractor_root)  «Verify the relations section begins with its Markdown header.»
        def test_flow_section_is_list_of_strings(self, extractor_root)  «Verify the flow formatter returns a list of strings.»
        def test_flow_section_starts_with_header(self, extractor_root)  «Verify the flow section begins with its Markdown header.»
        def test_api_section_is_list_of_strings(self, extractor_root)  «Verify the API formatter returns a list of strings.»
        def test_api_section_starts_with_header(self, extractor_root)  «Verify the API section begins with its Markdown header.»
        def test_parser_trust_section_is_list_of_strings(self, extractor_root)  «Verify the parser trust formatter returns a list of strings.»
        def test_parser_trust_section_contains_aggregate_table_header(self, extractor_root)  «Verify parser trust output includes the project-wide aggregate table.»
        def test_parser_trust_section_excludes_unsupported_from_aggregate_rows(self)  «Verify unsupported files are counted separately, not rendered as an unknown parser row.»
        def test_flow_lines_contain_only_valid_stages(self, extractor_root)  «Verify every rendered flow tag uses a stage from the valid set.»

    class TestStructureJsonSchema  «build_structure_json must conform to the career-graph schema.»:
        def _build_structure(self, extractor_root)  «Build structure JSON for the extractor project fixture.»
        def test_all_nodes_have_required_keys(self, extractor_root)  «Verify every generated graph node contains the required schema keys.»
        def test_all_relationships_have_required_keys(self, extractor_root)  «Verify every generated graph relationship contains the required keys.»
        def test_node_ids_unique(self, extractor_root)  «Verify generated graph node identifiers are unique.»
        def test_relationship_endpoints_reference_existing_nodes(self, extractor_root)  «Verify every relationship endpoint points at an existing node id.»

    class TestApiParser  «Contract tests for the api_parser module.»:
        def _build_file_reports(self, root)  «Build parsed file reports for a project root used by API parser tests.»
        def test_detect_mcp_tools_returns_list(self, extractor_root)  «Verify detect_mcp_tools returns an empty list for the extractor project.»
        def test_detect_cli_entries_finds_no_tests(self, extractor_root)  «Verify detected CLI entries never point at test files.»
        def test_identify_core_surface_excludes_tests(self, extractor_root)  «Verify core-surface candidates exclude files from test directories.»
        def test_identify_core_surface_excludes_minified(self)  «Verify minified vendor files are excluded from core-surface candidates.»
        def test_identify_core_surface_excludes_internal_parser_helpers(self)  «Verify parser-side JS helper scripts are excluded from API/MCP candidates.»
        def test_identify_core_surface_excludes_benchmark_files(self)  «Verify benchmark harness files are excluded from API/MCP candidates.»
        def test_format_api_surface_returns_list_of_strings(self, extractor_root)  «Verify format_api_surface returns Markdown-ready string lines.»
        def test_format_api_surface_no_longer_reports_missing_http_surface(self, extractor_root)  «Verify the extractor project no longer reports a missing HTTP surface.»
        def test_format_api_surface_includes_candidates(self, extractor_root)  «Verify the formatted API surface includes candidate entries.»
        def test_format_api_surface_includes_suggestions(self, extractor_root)  «Verify the formatted API surface includes automation suggestions when MCP is enabled.»
        def test_format_api_surface_excludes_mcp_by_default(self, extractor_root)  «Verify the formatted API surface excludes MCP hints when include_mcp is off.»
        def test_main_repo_cli_entries_detected(self, repo_root)  «Verify CLI entry points are detected in the main repository.»
        def test_main_repo_core_surface_includes_task_database(self, repo_root)  «Verify the main repo exposes task-database code as a core-surface candidate.»

    class TestFeatureExposure  «Contract tests for feature_exposure module.»:
        def _build_file_reports(self, root)  «Build parsed file reports for a project root used by exposure tests.»
        def test_detect_data_formats_returns_produce_consume(self, extractor_root)  «Verify detect_data_formats returns produce and consume maps.»
        def test_detect_data_formats_from_synthetic_json_write(self, tmp_dir, make_js_file)  «Verify JSON write patterns are classified as produced formats.»
        def test_detect_data_formats_from_synthetic_csv_read(self, tmp_dir, make_js_file)  «Verify CSV read patterns are classified as consumed formats.»
        def test_detect_data_formats_excludes_test_files(self, tmp_dir, make_js_file)  «Verify data-format detection ignores files recognized as tests.»
        def test_detect_schemas_finds_schema_and_template_files(self)  «Verify detect_schemas tags schema and template file paths correctly.»
        def test_detect_connectors_finds_class(self, tmp_dir, make_js_file)  «Verify connector classes are detected from JavaScript source text.»
        def test_detect_connectors_finds_mapping_function(self, tmp_dir, make_js_file)  «Verify mapping functions are detected from JavaScript source text.»
        def test_detect_connectors_deduplicates(self, tmp_dir, make_js_file)  «Verify repeated mapping references collapse to one connector result.»
        def test_detect_connectors_excludes_normalize_variable(self, tmp_dir, make_js_file)  «Verify variable names alone do not trigger false connector matches.»
        def test_detect_http_apis_collects_from_report(self)  «Verify detect_http_apis forwards route entries already present in reports.»
        def test_build_exposure_has_required_keys(self, extractor_root)  «Verify build_exposure returns the expected top-level keys.»
        def test_analyze_bridge_detects_shared_json(self)  «Verify analyze_bridge marks mutually compatible JSON flows as bridge-ready.»
        def test_analyze_bridge_detects_missing_direction(self)  «Verify analyze_bridge reports formats that lack a compatible direction.»
        def test_analyze_bridge_recognizes_connector_by_name(self)  «Verify connector-name matching suppresses unnecessary reverse mapping gaps.»
        def test_format_exposure_section_returns_list(self)  «Verify format_exposure_section returns Markdown-ready string lines.»
        def test_format_bridge_section_returns_list(self)  «Verify format_bridge_section returns Markdown-ready string lines.»
        def test_main_repo_exposure_has_json_format(self, repo_root)  «Verify the main repository exposure report includes JSON output support.»
        def test_main_repo_exposure_has_http_endpoints(self, repo_root)  «Verify the main repository exposure report includes HTTP API entries.»

    class TestSemanticGraph  «Canonical semantic graph must produce valid typed nodes and edges.»:
        def _build_graph(self, extractor_root)  «Build a semantic graph for the extractor project fixture.»
        def test_graph_has_file_nodes(self, extractor_root)  «Verify the semantic graph contains at least one file node.»
        def test_all_nodes_have_required_fields(self, extractor_root)  «Verify every node in the graph has id, kind, name, and file.»
        def test_all_edges_reference_existing_nodes(self, extractor_root)  «Verify every edge source and target resolve to known nodes.»
        def test_node_ids_are_unique(self, extractor_root)  «Verify all node IDs in the graph are unique.»
        def test_defines_edges_exist(self, extractor_root)  «Verify at least one DEFINES edge is created for Python functions.»
        def test_python_functions_have_high_confidence(self, extractor_root)  «Verify Python function nodes carry high confidence scores.»

    class TestCallGraph  «Call-site extraction must produce valid call entries.»:
        def test_python_parser_emits_calls(self, make_py_file)  «Verify parse_report emits call entries for calls inside functions.»
        def test_calls_contain_enclosing_function(self, make_py_file)  «Verify each call entry records the name of the enclosing function.»
        def test_calls_have_line_numbers(self, make_py_file)  «Verify each call-site entry includes a non-negative line number.»
        def test_parse_report_calls_forwarded_via_parse_file_report(self, make_py_file)  «Verify app.parse_file_report forwards call-site data for Python files.»

    class TestCanonicalEndpoints  «CanonicalEndpoint records must be well-formed.»:
        def test_endpoints_have_method_and_path(self)  «Verify CanonicalEndpoint records always carry non-empty method and path.»
        def test_path_params_extracted(self)  «Verify path parameters like :id and {name} are extracted correctly.»

    class TestOpenAPIExport  «build_openapi_31 must produce a valid OpenAPI 3.1 structure.»:
        def _make_route_graph(self)  «Build a minimal SemanticGraph with one route node for export tests.»
        def test_openapi_has_required_fields(self)  «Verify the OpenAPI export contains openapi, info, and paths keys.»
        def test_paths_include_detected_routes(self)  «Verify detected route paths appear under the OpenAPI paths object.»
        def test_operations_have_operation_id(self)  «Verify each path operation contains an operationId field.»
        def test_export_graph_json_structure(self, extractor_root)  «Verify export_graph_json returns the expected top-level keys.»

    class TestGraphExportIntegration  «Full integration: graph JSON and OpenAPI exports must be internally consistent.»:
        def _build_reports_and_graph(self, extractor_root)  «Scan the extractor project and build both reports and a semantic graph.»
        def test_graph_json_edges_reference_valid_nodes(self, extractor_root)  «Verify every edge in the exported graph JSON has valid source and target node IDs.»
        def test_build_openapi_produces_valid_structure(self, extractor_root)  «Verify build_openapi_31 produces a valid OpenAPI 3.1 document structure.»
        def test_cli_flags_produce_output_files(self, extractor_root, tmp_path)  «Verify --graph-json and --openapi write valid JSON files to disk.»

    def _validate_report(abs_path: str) -> FileReport  «Parse a file and validate the result against the FileReport schema.»

structure from tests/test_parsers.py:
    [file-summary] Smoke tests for each built-in parser using small temporary source fixtures.
    class ParserSmokeTests(TestCase)  «Smoke tests covering the individual parser modules on small fixtures.»:
        def _write_temp_file(self, suffix: str, content: str) -> str  «Write a temporary file for a parser smoke test and return its path.»
        def test_python_parser_parses_class_function_and_constant(self)  «Verify the Python parser extracts functions and constants from a simple module.»
        def test_html_parser_parses_title_meta_and_headings(self)  «Verify the HTML parser extracts title, meta, and heading entries.»
        def test_js_parser_parses_class_and_function(self)  «Verify the JS parser extracts a class and its documented method.»
        def test_css_parser_parses_selectors_variables_and_mixins(self)  «Verify the CSS parser extracts variables, mixins, and selectors.»
        def test_css_parser_deduplicates_banner_sections(self)  «Verify repeated banner comments are collapsed to a single section entry.»
        def test_markdown_parser_parses_frontmatter_and_headings(self)  «Verify the Markdown parser extracts front matter and heading entries.»
        def test_php_parser_parses_class_function_and_constant(self)  «Verify the PHP parser extracts classes, functions, and constants.»
        def test_php_parser_keeps_docblock_with_attribute_blocks(self)  «Verify PHP 8 attributes between a docblock and symbol do not break docstring capture.»
        def test_sql_parser_parses_tables_and_procedures(self)  «Verify the SQL parser extracts tables and procedures with names intact.»
        def test_sql_parser_handles_schema_qualified_tables_and_views(self)  «Verify schema-qualified CREATE statements are still recognized.»
        def test_js_parser_excludes_nested_arrow_functions(self)  «Arrow functions defined inside another function must not appear as top-level items.»
        def test_js_parser_parses_method_with_nested_paren_default(self)  «Class methods with default params containing () must be captured correctly.»
        def test_js_parser_parses_function_with_nested_paren_default(self)  «Function signatures with call-expression defaults must not be truncated.»
        def test_js_parser_handles_optional_chaining_class_fields_and_nested_destructuring(self)  «Modern JS/TS syntax should parse through the AST-backed helper without fallback heuristics.»
        def test_kotlin_parser_parses_package_class_function_and_constant(self)  «Verify the Kotlin parser extracts package, class, function, and constants.»
        def test_java_parser_parses_package_class_method_and_constant(self)  «Verify the Java parser extracts package, class, method, and constants.»
        def test_ipynb_parser_parses_cells_headings_and_python_symbols(self)  «Verify the notebook parser extracts cell items and Python symbols from code cells.»
        def test_cross_language_template_fixtures_keep_shared_shape(self)  «Verify template fixtures preserve shared symbols across supported languages.»


structure from tests/test_property.py:
    [file-summary] Property-based tests using Hypothesis. These tests generate hundreds of random file contents and verify that the extractor: (a) never raises an unhandled exception, (b) always returns output that conf
    _CODE_DEF_TYPES = ...  «Valid def types that carry docstrings»
    class TestParseFileReportInvariants  «parse_file_report must never raise and must always return valid shapes.»:
        def test_js_file_never_raises(self, tmp_path, content)  «Verify arbitrary JavaScript content never crashes parse_file_report.»
        def test_py_file_never_raises(self, tmp_path, content)  «Verify arbitrary Python content never crashes parse_file_report.»
        def test_css_file_never_raises(self, tmp_path, content)  «Verify arbitrary CSS content never crashes parse_file_report.»
        def test_html_file_never_raises(self, tmp_path, content)  «Verify arbitrary HTML content never crashes parse_file_report.»
        def test_json_file_never_raises(self, tmp_path, content)  «Verify arbitrary JSON content never crashes parse_file_report.»
        def test_relations_targets_are_never_blank(self, tmp_path, content)  «Verify every produced relation has a non-blank target string.»
        def test_flow_stages_are_always_valid(self, tmp_path, content)  «Verify every inferred flow item uses a known stage name.»

    class TestGitignoreFilterInvariants  «GitignoreFilter must never raise and must return bool from is_ignored.»:
        def test_is_ignored_always_returns_bool(self, tmp_path, patterns)  «Verify GitignoreFilter.is_ignored always returns a boolean value.»

    class TestFormatSectionInvariants  «format_*_section functions must never raise and must return list[str].»:
        def test_format_file_section_never_raises(self, report, rel_path)  «Verify file-section formatting accepts arbitrary valid report dicts.»
        def test_format_file_section_ends_with_blank_line(self, report, rel_path)  «Verify every formatted file section ends with a blank separator line.»
        def test_format_relations_section_never_raises(self, file_reports)  «Verify relations-section formatting accepts arbitrary tagged file reports.»
        def test_format_flow_section_never_raises(self, file_reports)  «Verify flow-section formatting accepts arbitrary tagged file reports.»


structure from tests/test_snapshots.py:
    [file-summary] Regression snapshot tests using syrupy. On the first run, syrupy writes the actual output to ``tests/__snapshots__/``. Every subsequent run diffs against that snapshot — any silent change in structure
    class TestExtractorSnapshots  «Snapshot the extractor's own spec output so regressions are caught.»:
        def test_flat_listing_snapshot(self, extractor_root, snapshot: SnapshotAssertion)  «Snapshot the flat file listing for the extractor project.»
        def test_relations_section_snapshot(self, extractor_root, snapshot: SnapshotAssertion)  «Snapshot the relations section rendered for the extractor project.»
        def test_flow_section_snapshot(self, extractor_root, snapshot: SnapshotAssertion)  «Snapshot the flow section rendered for the extractor project.»
        def test_app_py_defs_snapshot(self, extractor_root, snapshot: SnapshotAssertion)  «Snapshot the top-level non-structural symbols extracted from app.py.»

    class TestMainRepoSnapshots  «Snapshot relations and flow for key files in the main repo.»:
        def test_server_js_relations_snapshot(self, repo_root, snapshot: SnapshotAssertion)  «Snapshot normalized relation entries for the main repo server file.»
        def test_server_js_flow_snapshot(self, repo_root, snapshot: SnapshotAssertion)  «Snapshot normalized flow stages for the main repo server file.»
        def test_task_database_js_defs_snapshot(self, repo_root, snapshot: SnapshotAssertion)  «Snapshot exported function names from the main repo task database file.»

    def _extractor_file_reports(extractor_root: str) -> List[Tuple[str, Dict[str, Any]]]  «Build normalized file reports for the extractor project itself.»

structure from tests/fixtures/cross_language_template/README.md:
    [file-summary] Cross Language Template Fixtures
    [trust-moderate] [heading-1] # Cross Language Template Fixtures

structure from tests/fixtures/cross_language_template/TemplateService.java:
    [file-summary] No top-level file docstring detected
    [trust-moderate] APP_NAME = ...  «docstring: none»
    [trust-moderate] class TemplateService  «Template service module for parser parity tests.»:

    [trust-moderate] class UserService  «Service for user operations.»:

    [trust-moderate] [namespace] package fixtures.template  «docstring: none»

structure from tests/fixtures/cross_language_template/template.ipynb:
    APP_NAME = ...  «docstring: none»
    class UserService  «Service for user operations.»:

    def normalize_input(...)  «Normalize raw user input.»
    [notebook-metadata] cells=2; kernel=unknown  «Jupyter notebook metadata»
    [notebook-markdown-cell] # Template Notebook Shared parser template with comparable structures.  «Markdown notebook cell»
    [heading-1] # Template Notebook
    [notebook-code-cell] APP_NAME = 'SpecExtractor' class UserService: """Service for user operations.""" def fetch_by_id(self, user_id: int) -> dict: """Fetch one user by id.""" return  «Code notebook cell»

structure from tests/fixtures/cross_language_template/template.js:
    [file-summary] Template service module for parser parity tests.
    const APP_NAME  «Template service module for parser parity tests.»
    class UserService  «Service for user operations.»:
        fetchById(userId)  «Fetch one user by id.»

    function normalizeInput(raw)  «Normalize raw user input.»

structure from tests/fixtures/cross_language_template/template.kt:
    [file-summary] No top-level file docstring detected
    [trust-moderate] APP_NAME = ...  «Template service module for parser parity tests.»
    [trust-moderate] class UserService  «Service for user operations.»:

    [trust-moderate] fun fetchById(userId: Int)  «Fetch one user by id.»
    [trust-moderate] fun normalizeInput(raw: String)  «Normalize raw user input.»
    [trust-moderate] [namespace] package fixtures.template  «docstring: none»

structure from tests/fixtures/cross_language_template/template.php:
    [file-summary] Template service module for parser parity tests.
    const APP_NAME  «Template service module for parser parity tests.»
    class UserService  «Service for user operations.»:
        public function fetchById(int $userId) : array  «Fetch one user by id.»

    function normalizeInput(string $raw) : string  «Normalize raw user input.»
    [note] [warning] Tree-sitter PHP backend is unavailable; PHP extraction is running in regex fallback mode.

structure from tests/fixtures/cross_language_template/template.py:
    [file-summary] Template service module for parser parity tests.
    APP_NAME = ...  «docstring: none»
    class UserService  «Service for user operations.»:
        def fetch_by_id(self, user_id: int) -> dict  «Fetch one user by id.»

    def normalize_input(raw: str) -> str  «Normalize raw user input.»

structure from tests/fixtures/cross_language_template/template.sql:
    [file-summary] Template service schema for parser parity tests
    [table] CREATE TABLE user_service  «Template service schema for parser parity tests»
    [view] CREATE VIEW user_service_view  «Fetch one user by id»

structure from tests/fixtures/cross_language_template/template.ts:
    [file-summary] Template service module for parser parity tests.
    const APP_NAME  «Template service module for parser parity tests.»
    class UserService  «Service for user operations.»:
        fetchById(userId: number) : { id: number }  «Fetch one user by id.»

    function normalizeInput(raw: string) : string  «Normalize raw user input.»

---

## Relations structure

relations from __init__.py:
    [import-from] __future__
    [import-from] app
    [import-from] api_server
    [import-from] analysis.feature_exposure
    [import-from] analysis.semantic_graph
    [import-from] scanner.registry

relations from api_server.py:
    [import-from] __future__
    [import] argparse
    [import] json
    [import] os
    [import-from] http
    [import-from] http.server
    [import-from] typing
    [import-from] urllib.parse
    [import-from] analysis.feature_exposure
    [import-from] analysis.semantic_graph
    [import-from] scanner.parser_dispatch
    [import-from] scanner.report_contracts
    [import-from] scanner.walker

relations from app.py:
    [import-from] __future__
    [import-from] scanner.walker
    [import-from] scanner.parser_dispatch
    [import-from] scanner.report_contracts
    [import-from] cli.runner

relations from analysis/api_surface.py:
    [import] os
    [import] re
    [import-from] pathlib
    [import-from] typing
    [import-from] analysis.utils
    [import-from] scanner.report_contracts

relations from analysis/feature_exposure.py:
    [import-from] __future__
    [import] os
    [import] re
    [import-from] pathlib
    [import-from] typing
    [import-from] analysis.utils
    [import-from] scanner.report_contracts

relations from analysis/semantic_graph.py:
    [import-from] __future__
    [import] os
    [import] re
    [import-from] dataclasses
    [import-from] enum
    [import-from] typing
    [import-from] scanner.report_contracts
    [import-from] analysis.feature_exposure

relations from analysis/utils.py:
    [import-from] __future__
    [import-from] pathlib

relations from benchmarks/run.py:
    [import-from] __future__
    [import] argparse
    [import] json
    [import] shutil
    [import] subprocess
    [import] sys
    [import-from] collections
    [import-from] datetime
    [import-from] pathlib
    [import-from] typing
    [import-from] scanner.report_contracts
    [import-from] scanner

relations from cli/runner.py:
    [import-from] __future__
    [import] argparse
    [import] datetime
    [import] json
    [import] os
    [import] sys
    [import-from] pathlib
    [import-from] typing
    [import] analysis.feature_exposure
    [import] reporting.markdown_sections
    [import-from] reporting.html_report
    [import] scanner.walker
    [import] scanner.parser_dispatch
    [import] scanner.registry
    [import-from] scanner.report_contracts
    [import-from] analysis.semantic_graph

relations from docstring/docstring_checker.py:
    [import-from] __future__
    [import] ast
    [import] os
    [import] re
    [import] sys
    [import-from] pathlib
    [import-from] typing
    [import] yaml
    [import-from] scanner.parser_dispatch
    [import-from] scanner.walker
    [import] argparse

relations from docstring/templates/python_template.py:
    [import-from] __future__
    [import-from] typing

relations from examples/custom_parser_plugin.py:
    [import-from] __future__
    [import-from] extract_project_spec

relations from examples/toml_parser.py:
    [import-from] __future__
    [import] tomllib
    [import-from] typing

relations from parsers/css_parser.py:
    [import] re
    [import-from] typing
    [import-from] tree_sitter_languages

relations from parsers/csv_parser.py:
    [import-from] __future__
    [import] csv
    [import] io
    [import] re
    [import-from] typing

relations from parsers/html_parser.py:
    [import-from] html.parser
    [import-from] typing

relations from parsers/ipynb_parser.py:
    [import-from] __future__
    [import] ast
    [import] json
    [import] re
    [import-from] typing

relations from parsers/java_parser.py:
    [import-from] __future__
    [import] re
    [import-from] typing

relations from parsers/js_ast_helper.mjs:
    [import] node:fs
    [import] @babel/parser

relations from parsers/js_parser.py:
    [import-from] __future__
    [import] json
    [import] os
    [import] subprocess
    [import-from] typing

relations from parsers/json_parser.py:
    [import-from] __future__
    [import] json
    [import-from] typing

relations from parsers/kotlin_parser.py:
    [import-from] __future__
    [import] re
    [import-from] typing

relations from parsers/md_parser.py:
    [import] re
    [import-from] typing

relations from parsers/php_parser.py:
    [import] re
    [import-from] typing
    [import-from] tree_sitter_languages

relations from parsers/python_parser.py:
    [import] ast
    [import] re
    [import-from] typing

relations from parsers/sql_parser.py:
    [import] re
    [import-from] typing

relations from parsers/yaml_parser.py:
    [import-from] __future__
    [import] re
    [import-from] typing
    [import] yaml

relations from reporting/html_report.py:
    [import-from] __future__
    [import] html
    [import] json
    [import] re
    [import-from] typing
    [import] reporting.markdown_sections
    [import-from] scanner.report_contracts
    [import-from] analysis.semantic_graph

relations from reporting/markdown_sections.py:
    [import-from] __future__
    [import] json
    [import] os
    [import-from] dataclasses
    [import-from] pathlib
    [import-from] typing
    [import-from] scanner
    [import-from] scanner.report_contracts
    [import-from] analysis

relations from scanner/parser_dispatch.py:
    [import-from] __future__
    [import] ast
    [import] json
    [import] os
    [import-from] pathlib
    [import-from] typing
    [import-from] scanner
    [import-from] scanner.report_contracts
    [import] yaml

relations from scanner/registry.py:
    [import-from] __future__
    [import] importlib
    [import] os
    [import] sys
    [import-from] typing
    [import-from] scanner

relations from scanner/report_contracts.py:
    [import-from] __future__
    [import-from] dataclasses
    [import-from] typing

relations from scanner/report_diagnostics.py:
    [import-from] __future__
    [import-from] typing

relations from scanner/report_normalize.py:
    [import-from] __future__
    [import] ast
    [import] io
    [import] json
    [import] re
    [import] tokenize
    [import-from] pathlib
    [import-from] typing
    [import-from] scanner.report_contracts

relations from scanner/trust_policy.py:
    [import-from] __future__
    [import] json
    [import] os
    [import-from] typing
    [import] yaml

relations from scanner/walker.py:
    [import-from] __future__
    [import] fnmatch
    [import] os
    [import-from] typing

relations from tests/conftest.py:
    [import-from] __future__
    [import] os
    [import] sys
    [import] tempfile
    [import-from] typing
    [import] pytest
    [import-from] scanner.walker

relations from tests/test_app.py:
    [import] json
    [import] os
    [import] subprocess
    [import] sys
    [import] tempfile
    [import] unittest
    [import] urllib.error
    [import] urllib.request
    [import-from] threading
    [import-from] unittest.mock
    [import] pytest
    [import] app
    [import] api_server
    [import] extract_project_spec
    [import] reporting.markdown_sections
    [import] scanner.parser_dispatch
    [import] scanner.registry
    [import] scanner.walker
    [import] docstring.docstring_checker
    [import] importlib
    [import-from] cli.runner
    [import-from] scanner.report_contracts

relations from tests/test_benchmarks.py:
    [import-from] __future__
    [import] tempfile
    [import] unittest
    [import-from] pathlib
    [import-from] benchmarks

relations from tests/test_contracts.py:
    [import-from] __future__
    [import] os
    [import-from] typing
    [import] pytest
    [import-from] pydantic
    [import] app
    [import] extract_project_spec
    [import] reporting.markdown_sections
    [import-from] scanner.report_contracts
    [import] scanner.walker
    [import] re
    [import] analysis.api_surface
    [import] analysis.feature_exposure
    [import-from] analysis.semantic_graph
    [import-from] parsers.python_parser
    [import] json
    [import] subprocess
    [import] sys

relations from tests/test_parsers.py:
    [import] importlib
    [import] os
    [import] tempfile
    [import] unittest
    [import] app

relations from tests/test_property.py:
    [import-from] __future__
    [import] os
    [import] string
    [import] pytest
    [import-from] hypothesis
    [import] app
    [import] reporting.markdown_sections
    [import] scanner.walker

relations from tests/test_snapshots.py:
    [import-from] __future__
    [import] os
    [import-from] typing
    [import] pytest
    [import-from] syrupy.assertion
    [import] app
    [import] reporting.markdown_sections
    [import] scanner.registry
    [import] scanner.walker

---

## Flow structure

flow from api_server.py:
    input -> transform -> output
    [input] _read_json_body, build_service_openapi, scan_project_handler, openapi_handler
    [transform] _normalize_root, _normalize_file_path, _collect_file_reports, _parse_confidence
    [output] _send_common_headers, _send_json, serve_api

flow from app.py:
    transform
    [transform] parse_file_report

flow from analysis/api_surface.py:
    transform
    [transform] _is_internal_parser_helper, format_api_surface

flow from analysis/feature_exposure.py:
    transform
    [transform] detect_data_formats, build_exposure, format_exposure_section, format_bridge_section

flow from analysis/semantic_graph.py:
    input -> transform -> output
    [input] build_openapi_31
    [transform] _extract_path_params, build_semantic_graph, build_structure_json, build_canonical_endpoints
    [output] export_graph_json

flow from analysis/utils.py:
    input
    [input] read_text

flow from benchmarks/run.py:
    input -> transform -> state -> output
    [input] _load_json
    [transform] _build_file_reports
    [state] _write_accuracy_report
    [output] _render_accuracy_markdown

flow from benchmarks/fixtures/css_php_sql/src/example.php:
    input -> transform
    [input] fetchById
    [transform] helper_format

flow from docstring/docstring_checker.py:
    input -> transform
    [input] _discover_standards_paths, load_standards
    [transform] _extract_params_from_sig, format_quality_label, _print_summary

flow from docstring/templates/javascript_template.js:
    transform -> state
    [transform] parseFile, buildReport
    [state] reset

flow from docstring/templates/python_template.py:
    transform -> state
    [transform] parse_file, build_report
    [state] _internal_reset

flow from examples/toml_parser.py:
    transform
    [transform] _summarize, parse

flow from parsers/css_parser.py:
    transform
    [transform] _parse_with_tree_sitter, parse

flow from parsers/csv_parser.py:
    transform
    [transform] parse

flow from parsers/html_parser.py:
    transform
    [transform] parse

flow from parsers/ipynb_parser.py:
    transform
    [transform] _summary, _parse_python_defs, parse

flow from parsers/java_parser.py:
    transform
    [transform] _javadoc_summary, parse

flow from parsers/js_ast_helper.mjs:
    transform
    [transform] docSummary

flow from parsers/js_parser.py:
    transform
    [transform] parse, parse_report

flow from parsers/json_parser.py:
    transform
    [transform] _summarize, parse

flow from parsers/kotlin_parser.py:
    transform
    [transform] _kdoc_summary, parse

flow from parsers/md_parser.py:
    transform
    [transform] parse

flow from parsers/php_parser.py:
    transform
    [transform] _phpdoc_summary, _build_class_ranges, _parse_with_tree_sitter, _parse_with_regex

flow from parsers/python_parser.py:
    transform -> state
    [transform] _comment_summary, _parse_impl, parse, parse_report
    [state] visit_AsyncFunctionDef

flow from parsers/sql_parser.py:
    transform
    [transform] parse

flow from parsers/yaml_parser.py:
    transform
    [transform] _summarize_yaml, _parse_with_pyyaml, _parse_with_regex, parse

flow from reporting/html_report.py:
    output
    [output] render_html_report

flow from reporting/markdown_sections.py:
    transform
    [transform] _resolve_docstring_quality_formatter, format_file_section, format_parser_trust_section, format_benchmarks_section

flow from scanner/parser_dispatch.py:
    transform
    [transform] _get_parser, _parser_spec_metadata, _collect_parser_diagnostics, parse_file_report

flow from scanner/registry.py:
    transform -> state
    [transform] register_parser, parser_specs, parser_specs_ref, parser_cache_ref
    [state] parser_cache_ref

flow from scanner/report_contracts.py:
    transform
    [transform] ParserMeta

flow from scanner/report_normalize.py:
    input -> transform
    [input] read_text_file
    [transform] normalize_file_summary_text, docblock_summary, normalize_summary_from_mapping, extract_python_module_docstring

flow from scanner/trust_policy.py:
    input -> transform
    [input] load_benchmark_confidence, load_confidence_floors
    [transform] parser_capability_status, enrich_parser_metadata

flow from scanner/walker.py:
    input -> transform
    [input] _load_cascade, maybe_load, _load
    [transform] _build_flat_listing, build_flat_listing, _build_folder_structure_lines, build_folder_structure_lines

flow from tests/conftest.py:
    transform
    [transform] extractor_root, gi_extractor

flow from tests/test_app.py:
    input -> transform -> state -> output
    [input] test_docstring_checker_load_standards_merges_folder_scoped_overrides, test_api_server_scan_endpoint_returns_structure, test_api_server_scan_endpoint_rejects_roots_outside_allowlist, test_service_openapi_matches_committed_contract
    [transform] test_parse_file_imports_python_parser_from_parsers_subfolder, test_parse_file_imports_css_parser_and_extracts_selectors, test_build_flat_listing_includes_directories_and_files, test_build_folder_structure_lines_use_relative_paths
    [state] test_output_html_writes_self_contained_report, setUp, test_spec_generation_for_main_repo_writes_valid_markdown
    [output] test_format_file_section_renders_file_summary, test_public_api_exports_versioned_surface, test_api_server_health_endpoint, test_api_server_scan_endpoint_returns_structure

flow from tests/test_benchmarks.py:
    state -> output
    [state] test_write_accuracy_report_persists_markdown_file
    [output] test_render_accuracy_markdown_includes_core_sections

flow from tests/test_contracts.py:
    input -> transform -> state -> output
    [input] test_detect_data_formats_from_synthetic_csv_read, TestOpenAPIExport, test_openapi_has_required_fields, test_build_openapi_produces_valid_structure
    [transform] _validate_report, _build_file_reports, test_parser_trust_section_is_list_of_strings, test_parser_trust_section_contains_aggregate_table_header
    [state] test_detect_data_formats_from_synthetic_json_write
    [output] test_real_server_js_conforms_to_schema, test_python_parser_emits_calls, TestOpenAPIExport, test_export_graph_json_structure

flow from tests/test_parsers.py:
    transform -> state
    [transform] ParserSmokeTests, test_python_parser_parses_class_function_and_constant, test_html_parser_parses_title_meta_and_headings, test_js_parser_parses_class_and_function
    [state] _write_temp_file

flow from tests/test_property.py:
    transform
    [transform] TestParseFileReportInvariants, TestFormatSectionInvariants, test_format_file_section_never_raises, test_format_file_section_ends_with_blank_line

flow from tests/test_snapshots.py:
    transform -> output
    [transform] _extractor_file_reports, TestExtractorSnapshots
    [output] test_server_js_relations_snapshot, test_server_js_flow_snapshot

flow from tests/fixtures/cross_language_template/TemplateService.java:
    input -> transform
    [input] fetchById
    [transform] normalizeInput

flow from tests/fixtures/cross_language_template/template.ipynb:
    transform
    [transform] normalize_input

flow from tests/fixtures/cross_language_template/template.js:
    input -> transform
    [input] fetchById
    [transform] normalizeInput

flow from tests/fixtures/cross_language_template/template.kt:
    input -> transform
    [input] fetchById
    [transform] normalizeInput

flow from tests/fixtures/cross_language_template/template.php:
    input -> transform
    [input] fetchById
    [transform] normalizeInput

flow from tests/fixtures/cross_language_template/template.py:
    input -> transform
    [input] fetch_by_id
    [transform] normalize_input

flow from tests/fixtures/cross_language_template/template.ts:
    input -> transform
    [input] fetchById
    [transform] normalizeInput

---

## API endpoints

cli entry points:
    [cli] api_server.py — argparse CLI
    [cli] app.py — script entry (__main__)
    [cli] benchmarks/run.py — argparse CLI
    [cli] cli/runner.py — argparse CLI
    [cli] docstring/docstring_checker.py — argparse CLI
    [cli] parsers/js_ast_helper.mjs — process.argv CLI

core surface candidates for API exposure:
    [candidate] scanner/registry.py: register_parser, has_docstring_checker, docstring_checker_module, code_doc_types, structural_item_types (+3 more)
    [candidate] scanner/report_normalize.py: compact_text, normalize_file_summary_text, docblock_summary, normalize_summary_from_mapping, read_text_file (+3 more)
    [candidate] analysis/feature_exposure.py: detect_data_formats, detect_schemas, detect_connectors, detect_http_apis, build_exposure (+3 more)
    [candidate] reporting/markdown_sections.py: FileSectionOptions, trust_badge_prefix, format_file_section, format_parser_trust_section, format_benchmarks_section (+3 more)
    [candidate] scanner/report_contracts.py: DefEntry, RelationEntry, FlowEntry, ApiEntry, CallEntry (+3 more)
    [candidate] reporting/html_report.py: render_html_report, _slugify, _html_badge, _trust_badge_prefix

api from api_server.py:
    [route] GET /api/health
    [route] POST /api/parse-file
    [route] POST /api/scan

---
*82 files indexed · generated by extract_project_spec.py*