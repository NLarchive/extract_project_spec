"""Canonical semantic graph model for map_project.

Defines the typed intermediate model that separates symbol discovery,
relation resolution, and contract generation from rendered Markdown output.

Node kinds
----------
file          A source or data file in the project.
module        A logical module unit (derived from file path).
class         A class, interface, trait, or enum type.
function      A top-level or standalone callable.
method        A callable attached to a class.
constant      A named constant or module-level variable.
route         A detected HTTP endpoint.
schema        A JSON-schema, OpenAPI, or data-template file.
cli-command   A CLI entry point (argparse/click/process.argv).
mcp-tool      An MCP tool definition.

Edge kinds
----------
imports             A file or module imports another.
defines             A file or module defines a symbol.
calls               A callable invokes another callable.
instantiates        A callable instantiates a class.
inherits            A class extends or implements another.
decorates           A decorator is applied to a symbol.
reads               A callable reads from a file or data source.
writes              A callable writes to a file or data sink.
exposes             A file exposes a route or public symbol.
validates-with      An endpoint or function uses a validator/schema.
serializes-to       A callable serializes data to a format.
deserializes-from   A callable deserializes data from a format.
route-handled-by    A route is handled by a named function/class.
route-calls         A route handler calls another function.
schema-describes    A schema file describes a data type.

Confidence grades
-----------------
exact            AST-backed direct reference resolved to an internal node.
strong-inferred  High-confidence heuristic (named import resolves internally).
weak-inferred    Low-confidence heuristic (regex-based, unresolved external).

Primary entry points
--------------------
build_semantic_graph(file_reports, root)  ->  SemanticGraph
export_graph_json(graph, project_name)    ->  dict
build_openapi_31(graph, project_name)     ->  dict
build_canonical_endpoints(graph)          ->  List[CanonicalEndpoint]
"""

from __future__ import annotations

import os
import json
import hashlib
import ntpath
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple, cast

from scanner.report_contracts import FileReport
from scanner.version import VERSION


# ── Enumerations ──────────────────────────────────────────────────────────────


class NodeKind(str, Enum):
    """Canonical node kinds recognized by the semantic graph."""

    FILE = "file"
    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    CONSTANT = "constant"
    ROUTE = "route"
    SCHEMA = "schema"
    CLI_COMMAND = "cli-command"
    MCP_TOOL = "mcp-tool"


class EdgeKind(str, Enum):
    """Typed edge vocabulary for the canonical graph."""

    IMPORTS = "imports"
    DEFINES = "defines"
    CALLS = "calls"
    INSTANTIATES = "instantiates"
    INHERITS = "inherits"
    DECORATES = "decorates"
    READS = "reads"
    WRITES = "writes"
    EXPOSES = "exposes"
    VALIDATES_WITH = "validates-with"
    SERIALIZES_TO = "serializes-to"
    DESERIALIZES_FROM = "deserializes-from"
    ROUTE_HANDLED_BY = "route-handled-by"
    ROUTE_CALLS = "route-calls"
    SCHEMA_DESCRIBES = "schema-describes"


class Confidence(str, Enum):
    """Confidence grades for graph edges and nodes."""

    EXACT = "exact"
    STRONG = "strong-inferred"
    WEAK = "weak-inferred"


# ── Data classes ──────────────────────────────────────────────────────────────


@dataclass
class SemanticNode:
    """A typed, evidence-bearing node in the canonical semantic graph."""

    id: str
    kind: NodeKind
    name: str
    file: str
    line: int
    parser: str
    trust_level: str
    confidence: float
    evidence: str = ""
    parent_id: Optional[str] = None
    properties: Dict[str, Any] = field(default_factory=dict)
    start_line: Optional[int] = None
    end_line: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize this node to a JSON-safe dictionary.

        @returns: Dictionary with all node fields, omitting empty optional values.
        """
        d: Dict[str, Any] = {
            "id": self.id,
            "kind": self.kind.value,
            "name": self.name,
            "file": self.file,
            "line": self.line,
            "parser": self.parser,
            "trustLevel": self.trust_level,
            "confidence": round(self.confidence, 4),
        }
        d["start_line"] = self.start_line
        d["end_line"] = self.end_line
        if self.evidence:
            d["evidence"] = self.evidence[:200]
        if self.parent_id:
            d["parentId"] = self.parent_id
        if self.properties:
            d.update(self.properties)
        return d


@dataclass
class SemanticEdge:
    """A typed, evidence-bearing edge in the canonical semantic graph."""

    source_id: str
    target_id: str
    kind: EdgeKind
    confidence: Confidence
    direct: bool
    evidence: str = ""
    parser: str = ""
    source_line: int = 0
    source_column: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize this edge to a JSON-safe dictionary.

        @returns: Dictionary with all edge fields, omitting optional empty values.
        """
        d: Dict[str, Any] = {
            "source": self.source_id,
            "target": self.target_id,
            "kind": self.kind.value,
            "confidence": self.confidence.value,
            "direct": self.direct,
        }
        if self.evidence:
            d["evidence"] = self.evidence[:200]
        if self.parser:
            d["parser"] = self.parser
        if self.source_line:
            d["sourceLine"] = self.source_line
        if self.source_column is not None:
            d["column"] = self.source_column
        return d


@dataclass
class CanonicalEndpoint:
    """A structured HTTP endpoint extracted from the canonical semantic model."""

    method: str
    path: str
    handler_symbol_id: Optional[str]
    handler_file: str
    path_params: List[str]
    query_params: List[str]
    evidence: str
    parser: str
    confidence: Confidence
    schema_node_ids: List[str] = field(default_factory=list)

    def operation_id(self) -> str:
        """Generate an operationId from method and path.

        @returns: Snake-case string suitable for OpenAPI operationId.
        """
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", self.path).strip("_")
        return f"{self.method.lower()}_{slug or 'root'}"


# ── Symbol table ──────────────────────────────────────────────────────────────


class SymbolTable:
    """Indexes canonical nodes for cross-reference resolution.

    Supports lookup by stable ID, by declaring file, and by symbol name.
    The resolve() method applies a preference ordering (same-file, then any)
    so that local definitions shadow identically-named external symbols.
    """

    def __init__(self) -> None:
        """Initialize an empty symbol table."""
        self._by_id: Dict[str, SemanticNode] = {}
        self._by_file: Dict[str, List[SemanticNode]] = {}
        self._by_name: Dict[str, List[SemanticNode]] = {}

    def add(self, node: SemanticNode) -> None:
        """Add a node to the table; silently skips duplicate IDs.

        @param node: SemanticNode to index.
        """
        if node.id in self._by_id:
            return
        self._by_id[node.id] = node
        self._by_file.setdefault(node.file, []).append(node)
        self._by_name.setdefault(node.name, []).append(node)

    def get(self, node_id: str) -> Optional[SemanticNode]:
        """Return a node by its canonical ID, or None when absent.

        @param node_id: Stable node identifier to look up.
        @returns: Matching SemanticNode, or None.
        """
        return self._by_id.get(node_id)

    def contains(self, node_id: str) -> bool:
        """Return True when the node ID exists in the table.

        @param node_id: Stable node identifier to test.
        @returns: True when the node is present.
        """
        return node_id in self._by_id

    def by_file(self, file_path: str) -> List[SemanticNode]:
        """Return all nodes declared in a specific file.

        @param file_path: POSIX-style relative file path to look up.
        @returns: All nodes whose file field matches the given path.
        """
        return list(self._by_file.get(file_path, []))

    def by_name(self, name: str) -> List[SemanticNode]:
        """Return the indexed declarations with this exact name."""
        return list(self._by_name.get(name, []))

    def all_nodes(self) -> List[SemanticNode]:
        """Return all indexed nodes in insertion order.

        @returns: Complete list of SemanticNode objects.
        """
        return list(self._by_id.values())

    def resolve(
        self,
        name: str,
        caller_file: str,
        kind: Optional[NodeKind] = None,
    ) -> Optional[SemanticNode]:
        """Resolve a name reference to the most likely internal symbol.

        Preference order: same-file matching kind, same-file any kind,
        any file matching kind, any file first match.

        @param name: Symbol name to look up.
        @param caller_file: File from which the resolution is attempted.
        @param kind: Optional node kind to narrow the search.
        @returns: Best-match SemanticNode, or None when not resolvable.
        """
        candidates = self._by_name.get(name, [])
        if not candidates:
            return None
        for node in candidates:
            if node.file == caller_file and (kind is None or node.kind == kind):
                return node
        for node in candidates:
            if node.file == caller_file:
                return node
        for node in candidates:
            if kind is None or node.kind == kind:
                return node
        return candidates[0]


# ── Semantic graph ────────────────────────────────────────────────────────────


class SemanticGraph:
    """The canonical semantic graph holding all typed nodes and edges."""

    def __init__(self) -> None:
        """Initialize an empty semantic graph."""
        self.symbols = SymbolTable()
        self.root = ""
        self.unresolved_calls: List[Dict[str, Any]] = []
        self.edges: List[SemanticEdge] = []
        self._edge_keys: Set[Tuple[str, str, str, int, Optional[int]]] = set()

    def add_node(self, node: SemanticNode) -> None:
        """Add a node to the graph; silently deduplicates by ID.

        @param node: SemanticNode to add.
        """
        self.symbols.add(node)

    def add_edge(self, edge: SemanticEdge) -> None:
        """Add an edge, preserving distinct call-site lines.

        @param edge: SemanticEdge to add.
        """
        key = (edge.source_id, edge.target_id, edge.kind.value,
               edge.source_line if edge.kind == EdgeKind.CALLS else 0,
               edge.source_column if edge.kind == EdgeKind.CALLS else None)
        if key not in self._edge_keys:
            self._edge_keys.add(key)
            self.edges.append(edge)

    def get_nodes(self) -> List[SemanticNode]:
        """Return all nodes.

        @returns: All SemanticNode objects in the graph.
        """
        return self.symbols.all_nodes()

    def get_edges(self) -> List[SemanticEdge]:
        """Return all edges.

        @returns: All SemanticEdge objects in the graph.
        """
        return list(self.edges)

    def edges_from(self, node_id: str) -> List[SemanticEdge]:
        """Return all edges originating from a specific node.

        @param node_id: Source node identifier.
        @returns: Edges whose source matches the given ID.
        """
        return [e for e in self.edges if e.source_id == node_id]

    def edges_to(self, node_id: str) -> List[SemanticEdge]:
        """Return all edges pointing to a specific node.

        @param node_id: Target node identifier.
        @returns: Edges whose target matches the given ID.
        """
        return [e for e in self.edges if e.target_id == node_id]


# ── ID generation ─────────────────────────────────────────────────────────────


def make_node_id(
    kind: NodeKind,
    file: str,
    name: str = "",
    parent: str = "",
) -> str:
    """Generate a stable canonical ID for a semantic node.

    ID format by kind:
    - file       → ``file:<relative/path.ext>``
    - route      → ``route:<name>`` where name is ``METHOD:path``
    - schema     → ``schema:<relative/path.ext>``
    - others     → ``<kind>:<file>:<parent>.<name>`` or ``<kind>:<file>:<name>``

    @param kind: Node kind that determines the ID prefix.
    @param file: POSIX-style relative file path.
    @param name: Symbol name component of the ID.
    @param parent: Optional parent class or scope name.
    @returns: Stable string identifier suitable for graph keys.
    """
    file_norm = file.replace("\\", "/")
    if kind == NodeKind.FILE:
        return f"file:{file_norm}"
    if kind == NodeKind.ROUTE:
        return f"route:{name}"
    if kind == NodeKind.SCHEMA:
        return f"schema:{file_norm}"
    if parent:
        return f"{kind.value}:{file_norm}:{parent}.{name}"
    return f"{kind.value}:{file_norm}:{name}"


# ── Path parameter extraction ─────────────────────────────────────────────────

_PATH_PARAM_RE = re.compile(r"[:{]([A-Za-z_][A-Za-z0-9_]*)[:}]?")


def _extract_path_params(path: str) -> List[str]:
    """Extract named path parameters from a URL template string.

    Handles both ``:param`` (Express/Flask) and ``{param}`` (OpenAPI/FastAPI)
    styles while preserving declaration order.

    @param path: URL path template such as ``/api/tasks/:id`` or ``/api/{id}``.
    @returns: Ordered list of parameter names found in the path.
    """
    return list(dict.fromkeys(_PATH_PARAM_RE.findall(path)))


# ── Internal constants ────────────────────────────────────────────────────────

_DEF_KIND_MAP: Dict[str, NodeKind] = {
    "function": NodeKind.FUNCTION,
    "class": NodeKind.CLASS,
    "method": NodeKind.METHOD,
    "constant": NodeKind.CONSTANT,
    "interface": NodeKind.CLASS,
    "type-alias": NodeKind.CLASS,
    "trait": NodeKind.CLASS,
    "enum": NodeKind.CLASS,
}

_STRUCTURAL_DEF_TYPES: Set[str] = {
    "note", "frontmatter",
    "heading-1", "heading-2", "heading-3", "heading-4", "heading-5", "heading-6",
    "meta", "title", "section",
    "csv-column", "csv-comment",
    "yaml-key", "yaml-job",
    "json-key", "json-array",
    "test", "describe",
    "call",
}

_HIGH_CONFIDENCE_TRUST = {"high"}
_MODERATE_CONFIDENCE_TRUST = {"moderate"}


def _iter_reports(file_reports: List[Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Return normalized (path, report) tuples from typed or legacy report lists."""
    pairs: List[Tuple[str, Dict[str, Any]]] = []
    def relative_path(value: Any) -> str:
        path = str(value).replace("\\", "/")
        if not path or path in {".", "./"} or path.startswith("/") or ntpath.splitdrive(path)[0] or ".." in path.split("/"):
            raise ValueError(f"Graph paths must be project-relative file paths: {path}")
        return path.removeprefix("./")
    for item in file_reports:
        if isinstance(item, tuple) and len(item) == 2:
            rel_path, report = item
            if isinstance(report, dict):
                pairs.append((relative_path(rel_path), report))
            continue
        if isinstance(item, dict):
            raw_path = item.get("path") or ""
            if raw_path:
                pairs.append((relative_path(raw_path), item))
    return sorted(pairs, key=lambda pair: pair[0])


def _confidence_grade(trust_level: str) -> Confidence:
    """Map a parser trust level to a graph confidence grade.

    @param trust_level: Parser trust level string from registry metadata.
    @returns: Corresponding Confidence enum value.
    """
    if trust_level in _HIGH_CONFIDENCE_TRUST:
        return Confidence.EXACT
    if trust_level in _MODERATE_CONFIDENCE_TRUST:
        return Confidence.STRONG
    return Confidence.WEAK


# ── Builder ────────────────────────────────────────────────────────────────────


def build_semantic_graph(
    file_reports: List[FileReport],
    root: str = "",
) -> "SemanticGraph":
    """Build a canonical semantic graph from collected file reports.

    Phases executed in order:
    1. Index file nodes and symbol nodes from parsed definitions.
    2. Build DEFINES edges from each file to its declared symbols.
    3. Resolve IMPORTS edges from the relation data.
    4. Resolve CALLS edges from call-site data when present.
    5. Build ROUTE nodes from detected API endpoints.
    6. Build SCHEMA nodes from feature-exposure schema detection.
    7. Resolve placeholder INHERITS edges to real node IDs.

    @param file_reports: Parsed file reports as returned by ``parse_file_report``.
    @param root: Absolute project root (reserved for future use).
    @returns: Populated SemanticGraph ready for export.
    """
    graph = SemanticGraph()
    graph.root = os.path.abspath(root) if root else ""

    # ── Phase 1 & 2: File + symbol nodes and DEFINES edges ────────────────────
    for rel_posix, report in _iter_reports(cast(List[Any], file_reports)):
        parser_meta = report.get("parser") or {}
        parser_name = str(parser_meta.get("module_name") or "unknown")
        trust_level = str(parser_meta.get("trust_level") or "moderate")
        parser_confidence = float(parser_meta["confidence"]) if parser_meta.get("confidence") is not None else 0.5
        conf_grade = _confidence_grade(trust_level)

        file_id = make_node_id(NodeKind.FILE, rel_posix)
        graph.add_node(SemanticNode(
            id=file_id,
            kind=NodeKind.FILE,
            name=rel_posix.split("/")[-1],
            file=rel_posix,
            line=0,
            parser=parser_name,
            trust_level=trust_level,
            confidence=parser_confidence,
            evidence=str(report.get("file_summary") or ""),
        ))

        for defn in report.get("defs") or []:
            defn_type = str(defn.get("type") or "")
            if defn_type in _STRUCTURAL_DEF_TYPES:
                continue
            defn_name = str(defn.get("name") or "")
            defn_parent = str(defn.get("parent") or "")
            defn_line = int(defn.get("line") or 0)
            defn_sig = str(defn.get("signature") or "")
            defn_doc = str(defn.get("docstring") or "")
            if not defn_name:
                continue
            node_kind = _DEF_KIND_MAP.get(defn_type)
            if node_kind is None:
                continue

            node_id = make_node_id(node_kind, rel_posix, defn_name, defn_parent)
            if graph.symbols.contains(node_id):
                base_id = f"{node_id}@{defn_line}"
                node_id = base_id
                suffix = 2
                while graph.symbols.contains(node_id):
                    node_id = f"{base_id}.{suffix}"
                    suffix += 1
            parent_id = file_id
            if defn_parent:
                parent_bases = {make_node_id(kind, rel_posix, defn_parent)
                                for kind in (NodeKind.CLASS, NodeKind.FUNCTION, NodeKind.METHOD)}
                parents = [candidate for candidate in graph.symbols.by_file(rel_posix)
                           if any(candidate.id == base or candidate.id.startswith(base + "@")
                                  for base in parent_bases)
                           and candidate.start_line is not None and candidate.end_line is not None
                           and candidate.start_line <= defn_line <= candidate.end_line]
                if parents:
                    parent_id = min(parents, key=lambda item: item.end_line - item.start_line).id

            graph.add_node(SemanticNode(
                id=node_id,
                kind=node_kind,
                name=defn_name,
                file=rel_posix,
                line=defn_line,
                parser=parser_name,
                trust_level=trust_level,
                confidence=parser_confidence,
                evidence=defn_doc or defn_sig,
                parent_id=parent_id,
                start_line=defn.get("start_line", defn_line or None),
                end_line=defn.get("end_line"),
            ))

            graph.add_edge(SemanticEdge(
                source_id=file_id,
                target_id=node_id,
                kind=EdgeKind.DEFINES,
                confidence=conf_grade,
                direct=True,
                evidence=defn_sig[:120],
                parser=parser_name,
                source_line=defn_line,
            ))

            # Placeholder INHERITS edges resolved later in Phase 7
            if node_kind == NodeKind.CLASS:
                for base_name in defn.get("bases") or []:
                    if base_name and base_name not in {"object", "Exception", "Error"}:
                        graph.add_edge(SemanticEdge(
                            source_id=node_id,
                            target_id=f"__unresolved__:{base_name}",
                            kind=EdgeKind.INHERITS,
                            confidence=Confidence.STRONG,
                            direct=True,
                            evidence=defn_sig[:120],
                            parser=parser_name,
                            source_line=defn_line,
                        ))

    # ── Phase 3: IMPORTS edges from relation data ─────────────────────────────
    for rel_posix, report in _iter_reports(cast(List[Any], file_reports)):
        file_id = make_node_id(NodeKind.FILE, rel_posix)
        parser_meta = report.get("parser") or {}
        parser_name = str(parser_meta.get("module_name") or "unknown")

        for rel in report.get("relations") or []:
            rel_kind = str(rel.get("kind") or "")
            target = str(rel.get("target") or "")
            if not target:
                continue
            if not (target.startswith(".") or target.startswith("/")):
                continue

            base_dir = "/".join(rel_posix.split("/")[:-1])
            resolved_base = os.path.normpath(
                os.path.join(base_dir, target) if base_dir else target
            ).replace("\\", "/")

            target_id = None
            for ext in ("", ".py", ".js", ".ts", ".mjs", ".jsx", ".tsx"):
                cid = f"file:{resolved_base}{ext}"
                if graph.symbols.contains(cid):
                    target_id = cid
                    break
            if target_id:
                graph.add_edge(SemanticEdge(
                    source_id=file_id,
                    target_id=target_id,
                    kind=EdgeKind.IMPORTS,
                    confidence=Confidence.EXACT,
                    direct=True,
                    evidence=f"{rel_kind} {target}",
                    parser=parser_name,
                ))

    # ── Phase 4: CALLS edges from call-site data ──────────────────────────────
    for rel_posix, report in _iter_reports(cast(List[Any], file_reports)):
        file_id = make_node_id(NodeKind.FILE, rel_posix)
        parser_meta = report.get("parser") or {}
        parser_name = str(parser_meta.get("module_name") or "unknown")
        trust_level = str(parser_meta.get("trust_level") or "moderate")
        call_confidence = Confidence.STRONG if trust_level == "high" else _confidence_grade(trust_level)

        for call in report.get("calls") or []:
            callee = str(call.get("callee") or call.get("name") or "")
            inside = str(call.get("inside") or call.get("parent") or "")
            call_line = int(call.get("line") or 0)
            raw_column = call.get("column")
            call_column = int(raw_column) if raw_column is not None else None
            evidence = str(call.get("evidence") or f"{callee}()")
            if not callee:
                continue

            # Locate the enclosing declaration by both name and source range.
            # This distinguishes methods with the same name in different classes.
            candidates = [node for node in graph.symbols.by_file(rel_posix)
                          if node.kind in (NodeKind.FUNCTION, NodeKind.METHOD)
                          and node.name == inside and call_line
                          and node.start_line is not None and node.end_line is not None
                          and node.start_line <= call_line <= node.end_line]
            if not candidates:
                graph.unresolved_calls.append({
                    "file": rel_posix, "line": call_line or None, "column": call_column,
                    "callee": callee, "inside": inside,
                    "reason": "unrecognized_caller" if inside else "module_scope",
                })
                continue
            source = min(candidates, key=lambda node: node.end_line - node.start_line)
            source_id = source.id
            if call.get("dynamic"):
                graph.unresolved_calls.append({
                    "file": rel_posix, "line": call_line, "column": call_column, "callee": callee,
                    "inside": inside, "source": source_id, "reason": "dynamic_callee",
                })
                continue

            # A name match is heuristic. Preserve ambiguous matches rather than
            # silently choosing an unrelated declaration with the same name.
            simple_name = callee.split(".")[-1]
            targets = [node for node in graph.symbols.by_name(simple_name)
                       if node.kind in (NodeKind.FUNCTION, NodeKind.METHOD)]
            local = [node for node in targets if node.file == rel_posix]
            targets = local or targets
            if callee.startswith(("self.", "this.")):
                targets = [node for node in targets if node.parent_id == source.parent_id]
            elif "." in callee:
                # The receiver's type/import binding is unknown; a matching
                # suffix alone is not evidence that this is the same callable.
                targets = []
            else:
                targets = [node for node in targets if node.kind == NodeKind.FUNCTION]
                nested = [node for node in targets if node.parent_id == source.id]
                same_scope = [node for node in targets if node.parent_id == source.parent_id]
                targets = nested or same_scope or targets
            if len(targets) == 1:
                target_node = targets[0]
                graph.add_edge(SemanticEdge(
                    source_id=source_id,
                    target_id=target_node.id,
                    kind=EdgeKind.CALLS,
                    confidence=call_confidence if target_node.file == rel_posix else Confidence.WEAK,
                    direct=True,
                    evidence=evidence[:120],
                    parser=parser_name,
                    source_line=call_line,
                    source_column=call_column,
                ))
            else:
                graph.unresolved_calls.append({
                    "file": rel_posix, "line": call_line, "column": call_column, "callee": callee,
                    "inside": inside, "source": source_id,
                    "reason": "ambiguous_callee" if targets else "unresolved_callee",
                })

    # ── Phase 5: ROUTE nodes from API detection ───────────────────────────────
    for rel_posix, report in _iter_reports(cast(List[Any], file_reports)):
        file_id = make_node_id(NodeKind.FILE, rel_posix)
        parser_meta = report.get("parser") or {}
        parser_name = str(parser_meta.get("module_name") or "unknown")
        trust_level = str(parser_meta.get("trust_level") or "moderate")
        parser_confidence = float(parser_meta["confidence"]) if parser_meta.get("confidence") is not None else 0.5

        for api in report.get("apis") or []:
            method = str(api.get("method") or "GET").upper()
            path = str(api.get("path") or "")
            if api.get("kind") != "route" or not path:
                continue
            route_label = f"{method}:{path}"
            route_id = make_node_id(NodeKind.ROUTE, rel_posix, route_label)
            if not graph.symbols.contains(route_id):
                graph.add_node(SemanticNode(
                    id=route_id,
                    kind=NodeKind.ROUTE,
                    name=f"{method} {path}",
                    file=rel_posix,
                    line=0,
                    parser=parser_name,
                    trust_level=trust_level,
                    confidence=parser_confidence,
                    evidence=f"{method} {path}",
                    properties={"method": method, "path": path},
                ))
            graph.add_edge(SemanticEdge(
                source_id=file_id,
                target_id=route_id,
                kind=EdgeKind.EXPOSES,
                confidence=Confidence.STRONG,
                direct=True,
                evidence=f"{method} {path}",
                parser=parser_name,
            ))

    # ── Phase 6: SCHEMA nodes from feature-exposure detection ─────────────────
    try:
        from analysis.feature_exposure import detect_schemas  # type: ignore
        schema_entries = detect_schemas(file_reports)
    except ImportError:
        schema_entries = []

    for entry in schema_entries:
        schema_file = str(entry.get("file") or "")
        schema_kind = str(entry.get("kind") or "schema")
        if not schema_file:
            continue
        schema_id = make_node_id(NodeKind.SCHEMA, schema_file)
        if not graph.symbols.contains(schema_id):
            graph.add_node(SemanticNode(
                id=schema_id,
                kind=NodeKind.SCHEMA,
                name=schema_file.split("/")[-1],
                file=schema_file,
                line=0,
                parser="json_parser",
                trust_level="high",
                confidence=0.90,
                evidence=schema_kind,
                properties={"schemaKind": schema_kind},
            ))
        # Link the file node to the schema node
        file_id = make_node_id(NodeKind.FILE, schema_file)
        if graph.symbols.contains(file_id):
            graph.add_edge(SemanticEdge(
                source_id=file_id,
                target_id=schema_id,
                kind=EdgeKind.SCHEMA_DESCRIBES,
                confidence=Confidence.STRONG,
                direct=True,
                evidence=schema_kind,
                parser="json_parser",
            ))

    # ── Phase 7: Resolve placeholder INHERITS edges ───────────────────────────
    resolved_edges: List[SemanticEdge] = []
    for edge in graph.edges:
        if not edge.target_id.startswith("__unresolved__:"):
            resolved_edges.append(edge)
            continue
        base_name = edge.target_id[len("__unresolved__:"):]
        source_node = graph.symbols.get(edge.source_id)
        caller_file = source_node.file if source_node else ""
        target_node = graph.symbols.resolve(base_name, caller_file, NodeKind.CLASS)
        if target_node:
            resolved_edges.append(SemanticEdge(
                source_id=edge.source_id,
                target_id=target_node.id,
                kind=EdgeKind.INHERITS,
                confidence=Confidence.STRONG,
                direct=True,
                evidence=edge.evidence,
                parser=edge.parser,
                source_line=edge.source_line,
            ))
        # Unresolvable INHERITS edges (to external libraries) are dropped.

    graph.edges = resolved_edges
    graph._edge_keys = {
        (e.source_id, e.target_id, e.kind.value, e.source_line if e.kind == EdgeKind.CALLS else 0,
         e.source_column if e.kind == EdgeKind.CALLS else None)
        for e in graph.edges
    }

    return graph


def build_structure_json(
    file_reports: List[FileReport],
    project_name: str = "Project",
) -> Dict[str, Any]:
    """Build a graph-display-compatible structure from collected file reports."""
    nodes: List[Dict[str, Any]] = []
    relationships: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}
    node_ids: Set[str] = set()

    def _add_node(
        node_id: str,
        name: str,
        labels: List[str],
        layer: int,
        parent: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        if node_id in node_ids:
            return
        node_ids.add(node_id)
        props: Dict[str, Any] = {"name": name, "layer": layer}
        if parent:
            props["parent"] = parent
        if extra:
            props.update(extra)
        nodes.append({"id": node_id, "labels": labels, "properties": props})

    def _add_rel(source: str, target: str, rel_type: str) -> None:
        relationships.append({"source": source, "target": target, "type": rel_type})

    normalized_reports: List[FileReport] = []
    dir_layers: Dict[str, int] = {}
    for rel_posix, report in _iter_reports(cast(List[Any], file_reports)):
        normalized_report = dict(report)
        normalized_report["path"] = rel_posix
        normalized_reports.append(normalized_report)

        parts = rel_posix.split("/")
        for depth in range(len(parts) - 1):
            dir_path = "/".join(parts[: depth + 1])
            if dir_path not in dir_layers:
                dir_layers[dir_path] = depth

    root_id = "root"
    _add_node(root_id, project_name, ["Domain"], 0)
    details[root_id] = {
        "title": project_name,
        "items": [f"<strong>Files:</strong> {len(normalized_reports)}"],
    }

    for dir_path, depth in sorted(dir_layers.items(), key=lambda x: x[0]):
        dir_id = f"dir:{dir_path}"
        dir_name = dir_path.split("/")[-1]
        parent_path = "/".join(dir_path.split("/")[:-1])
        parent_id = (
            f"dir:{parent_path}"
            if parent_path and parent_path in dir_layers
            else root_id
        )
        _add_node(dir_id, dir_name, ["Domain"], depth + 1, parent=parent_id)
        _add_rel(parent_id, dir_id, "HAS_SUBCATEGORY")

    max_dir_layer = max(dir_layers.values(), default=0) + 1
    for report in normalized_reports:
        rel_posix = str(report.get("path") or "")
        file_id = f"file:{rel_posix}"
        file_name = rel_posix.split("/")[-1]
        parent_dir = "/".join(rel_posix.split("/")[:-1])
        parent_id = (
            f"dir:{parent_dir}"
            if parent_dir and parent_dir in dir_layers
            else root_id
        )
        file_layer = max_dir_layer + 1
        summary = report.get("file_summary", "")
        defs = report.get("defs", [])
        relations = report.get("relations", [])
        flow = report.get("flow", [])
        parser_meta = report.get("parser") or {}
        completeness = report.get("completeness") or {}
        diagnostics = report.get("diagnostics") or []

        _add_node(
            file_id,
            file_name,
            ["File"],
            file_layer,
            parent=parent_id,
            extra={
                "summary": summary,
                "defCount": len(defs),
                "parserFamily": parser_meta.get("family", ""),
                "formatClass": parser_meta.get("format_class", ""),
                "formatDetail": parser_meta.get("format_detail", ""),
                "parserMode": parser_meta.get("parser_mode", ""),
                "parserTrust": parser_meta.get("trust_level", ""),
                "parserConfidence": parser_meta.get("confidence", 0),
                "completeness": completeness.get("status", "not-applicable"),
            },
        )
        _add_rel(parent_id, file_id, "HAS_FOUNDATION")

        items: List[str] = []
        if summary:
            items.append(summary)
        items.append(f"<strong>Definitions:</strong> {len(defs)}")
        if parser_meta:
            items.append(
                f"<strong>Parser:</strong> {parser_meta.get('module_name', 'unknown')} "
                f"({parser_meta.get('parser_mode', 'unknown')}, trust {parser_meta.get('trust_level', 'unknown')}, "
                f"confidence {parser_meta.get('confidence', 0):.2f})"
            )
            items.append(
                f"<strong>Classification:</strong> {parser_meta.get('family', 'unknown')} / "
                f"{parser_meta.get('format_class', 'unknown')} / "
                f"{parser_meta.get('format_detail', 'unknown')}"
            )
        if completeness and completeness.get("status") != "not-applicable":
            items.append(f"<strong>Completeness:</strong> {completeness.get('status')}")
        if diagnostics:
            items.append(f"<strong>Diagnostics:</strong> {len(diagnostics)} surfaced")
        if relations:
            imports = [
                rel.get("target")
                for rel in relations
                if rel.get("kind") in ("import", "import-from", "require")
            ]
            imports = [target for target in imports if isinstance(target, str)]
            if imports:
                items.append(f"<strong>Imports:</strong> {', '.join(imports[:8])}")
        if flow:
            stages = " \u2192 ".join(str(item.get("stage") or "") for item in flow)
            items.append(f"<strong>Flow:</strong> {stages}")
        details[file_id] = {"title": rel_posix, "items": items}

        for rel in relations:
            target = str(rel.get("target") or "")
            if target.startswith(".") or target.startswith("/"):
                base_dir = "/".join(rel_posix.split("/")[:-1])
                resolved = os.path.normpath(os.path.join(base_dir, target)).replace("\\", "/")
                target_id = None
                for candidate in (resolved, resolved + ".js", resolved + ".ts", resolved + ".py"):
                    cid = f"file:{candidate}"
                    if cid in node_ids:
                        target_id = cid
                        break
                if target_id:
                    _add_rel(file_id, target_id, "DEVELOPS")

    return {
        "rawNodes": nodes,
        "rawRelationships": relationships,
        "details": details,
        "meta": {"walkthroughEnabled": False},
        "configOverrides": {},
    }


# ── Canonical endpoint builder ────────────────────────────────────────────────


def build_canonical_endpoints(graph: SemanticGraph) -> List[CanonicalEndpoint]:
    """Build canonical endpoint records from ROUTE nodes in the semantic graph.

    Each route is enriched with path parameters, a best-effort handler binding,
    and schema linkage when matching schema nodes share name tokens with the path.

    @param graph: Populated semantic graph containing ROUTE nodes.
    @returns: Ordered list of canonical endpoints ready for contract assembly.
    """
    endpoints: List[CanonicalEndpoint] = []
    schema_ids = [n.id for n in graph.get_nodes() if n.kind == NodeKind.SCHEMA]

    for node in graph.get_nodes():
        if node.kind != NodeKind.ROUTE:
            continue

        method = str(node.properties.get("method") or "GET").upper()
        path = str(node.properties.get("path") or node.name)
        handler_file = node.file
        handler_symbol_id: Optional[str] = None

        # Explicit ROUTE_HANDLED_BY binding takes priority
        for edge in graph.edges_from(node.id):
            if edge.kind == EdgeKind.ROUTE_HANDLED_BY:
                handler_symbol_id = edge.target_id
                handler_node = graph.symbols.get(edge.target_id)
                if handler_node:
                    handler_file = handler_node.file
                break

        # Heuristic: first function in the same file as a fallback
        if handler_symbol_id is None:
            for sym in graph.symbols.by_file(handler_file):
                if sym.kind in (NodeKind.FUNCTION, NodeKind.METHOD):
                    handler_symbol_id = sym.id
                    break

        path_params = _extract_path_params(path)

        # Heuristic schema linkage via shared name tokens
        route_tokens = set(re.split(r"[/:{}_-]+", path.lower())) - {"", "api", "v1", "v2"}
        linked_schemas: List[str] = []
        for sid in schema_ids:
            schema_node = graph.symbols.get(sid)
            if not schema_node:
                continue
            schema_name = schema_node.name.lower()
            if any(tok in schema_name for tok in route_tokens if len(tok) > 2):
                linked_schemas.append(sid)

        endpoints.append(CanonicalEndpoint(
            method=method,
            path=path,
            handler_symbol_id=handler_symbol_id,
            handler_file=handler_file,
            path_params=path_params,
            query_params=[],
            evidence=node.evidence,
            parser=node.parser,
            confidence=Confidence.STRONG,
            schema_node_ids=linked_schemas,
        ))

    return endpoints


# ── Graph JSON export ─────────────────────────────────────────────────────────


def export_graph_json(
    graph: SemanticGraph,
    project_name: str = "Project",
) -> Dict[str, Any]:
    """Export the semantic graph to a JSON-serializable dictionary.

    The output contains typed nodes, typed edges, evidence, parser provenance,
    and confidence grades so downstream tools can consume the graph without
    scraping Markdown report sections.

    @param graph: Populated SemanticGraph to serialize.
    @param project_name: Display name for the root metadata field.
    @returns: JSON-safe dict with ``nodes``, ``edges``, and ``meta`` sections.
    """
    nodes = sorted((n.to_dict() for n in graph.get_nodes()), key=lambda n: n["id"])
    by_id = {n["id"]: n for n in nodes}
    for node in nodes:
        path = node["file"]
        if (not path or path in {".", "./"} or "\\" in path or path.startswith("/")
                or ntpath.splitdrive(path)[0] or ".." in path.split("/")):
            raise ValueError(f"Graph node file must be a POSIX-relative file path: {path!r}")
    edges = [e.to_dict() for e in graph.get_edges()]
    for edge in edges:
        if edge["source"] not in by_id or edge["target"] not in by_id:
            raise ValueError("Graph edges must reference existing nodes")
        if edge["kind"] == "calls":
            if by_id[edge["source"]]["kind"] not in {"function", "method"} or not edge.get("sourceLine"):
                raise ValueError("Call edges require an enclosing callable and source line")
            edge["file"] = by_id[edge["source"]]["file"]
            edge["line"] = edge["sourceLine"]
    edges.sort(key=lambda e: json.dumps(e, sort_keys=True, ensure_ascii=False))

    node_counts: Dict[str, int] = {}
    edge_counts: Dict[str, int] = {}
    for n in graph.get_nodes():
        node_counts[n.kind.value] = node_counts.get(n.kind.value, 0) + 1
    for e in graph.get_edges():
        edge_counts[e.kind.value] = edge_counts.get(e.kind.value, 0) + 1

    result = {
        "schemaVersion": "1.0",
        "schema_version": "1.0",
        "project": project_name,
        "meta": {
            "nodeCount": len(nodes),
            "edgeCount": len(edges),
            "nodeKinds": dict(sorted(node_counts.items())),
            "edgeKinds": dict(sorted(edge_counts.items())),
        },
        "nodes": nodes,
        "edges": edges,
        "unresolved_calls": sorted(graph.unresolved_calls,
                                   key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False)),
    }
    # Evidence can contain machine paths copied from source text. Redact
    # filesystem-looking tokens conservatively; declared route paths remain
    # usable as URL paths. Relative file paths and graph identifiers are kept.
    roots = set()
    if graph.root and len(graph.root.rstrip("/\\")) > 2:
        roots = {graph.root, graph.root.replace("\\", "/"), graph.root.replace("/", "\\")}
    root_patterns = [re.compile(re.escape(value) + r"[\\/]?", re.IGNORECASE if ntpath.splitdrive(value)[0] else 0)
                     for value in roots if value]
    windows_path = re.compile(r"(?i)(?<![\w])(?:[a-z]:[\\/]|\\\\[^\\/\s]+[\\/])[^\s\"'<>|),;]*")
    file_uri = re.compile(r"(?i)file://[^\s\"'<>),;]*")
    network_path = re.compile(r"(?<![\w:/])//[^\s\"'<>|,;]+")
    # Absolute POSIX names may contain punctuation and Unicode, not just word
    # characters. Matching a whole path-like token is intentionally conservative.
    unix_path = re.compile(r"(?<![\w/\]])/(?!/)(?:[^\s\"'<>|,;]+|(?=$|[\s\"']))")

    def scrub(value: Any, preserve_route: bool = False) -> Any:
        if isinstance(value, str):
            for pattern in root_patterns:
                value = pattern.sub(lambda match: "[project]/" if match.group(0)[-1] in "/\\" else "[project]", value)
            value = windows_path.sub("[absolute-path]", value)
            value = file_uri.sub("[absolute-path]", value)
            if not preserve_route and not value.startswith("route:"):
                value = network_path.sub("[absolute-path]", value)
                value = unix_path.sub("[absolute-path]", value)
            return value
        if isinstance(value, list):
            return [scrub(item) for item in value]
        if isinstance(value, dict):
            is_route = value.get("kind") == NodeKind.ROUTE.value
            result = {}
            for key, item in value.items():
                cleaned = scrub(item, preserve_route=is_route and key in {"name", "path"})
                # Redacted identifiers must stay unique and preserve references.
                if key in {"id", "source", "target", "parentId"} and isinstance(item, str) and cleaned != item:
                    cleaned += "#" + hashlib.sha256(item.encode("utf-8")).hexdigest()[:16]
                result[scrub(key)] = cleaned
            return result
        return value
    result = scrub(result)
    return result


# ── OpenAPI 3.1 export ────────────────────────────────────────────────────────


def build_openapi_31(
    graph: SemanticGraph,
    project_name: str = "Project",
    version: str = VERSION,
) -> Dict[str, Any]:
    """Build an OpenAPI 3.1 document from the canonical semantic graph.

    Endpoints are assembled from ROUTE nodes. Confidence and evidence are
    preserved via ``x-confidence`` and ``x-evidence`` vendor extensions so
    contract integrity information survives the rendering step.

    @param graph: Populated SemanticGraph as built by ``build_semantic_graph``.
    @param project_name: API title placed in the ``info`` block.
    @param version: API version string placed in the ``info`` block.
    @returns: OpenAPI 3.1 conformant dictionary suitable for ``json.dumps``.
    """
    paths: Dict[str, Any] = {}
    schemas: Dict[str, Any] = {}

    # Collect schema entries from SCHEMA nodes
    for node in graph.get_nodes():
        if node.kind == NodeKind.SCHEMA:
            schema_name = re.sub(r"[^A-Za-z0-9_]", "_", node.name.split(".")[0])
            schemas[schema_name] = {
                "type": "object",
                "description": node.evidence or f"Schema from {node.file}",
                "x-source-file": node.file,
                "x-confidence": node.trust_level,
            }

    for ep in build_canonical_endpoints(graph):
        path_obj = paths.setdefault(ep.path, {})
        method_lower = ep.method.lower()

        handler_summary = ""
        if ep.handler_symbol_id:
            handler_node = graph.symbols.get(ep.handler_symbol_id)
            if handler_node:
                handler_summary = handler_node.evidence or handler_node.name

        parameters: List[Dict[str, Any]] = [
            {
                "name": param,
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
                "x-source": "path-template",
            }
            for param in ep.path_params
        ]

        # Response schema reference when schema linkage is available
        response_schema: Dict[str, Any] = {"type": "object"}
        if ep.schema_node_ids:
            schema_node = graph.symbols.get(ep.schema_node_ids[0])
            if schema_node:
                ref_name = re.sub(r"[^A-Za-z0-9_]", "_", schema_node.name.split(".")[0])
                response_schema = {"$ref": f"#/components/schemas/{ref_name}"}

        path_obj[method_lower] = {
            "operationId": ep.operation_id(),
            "summary": handler_summary or f"{ep.method} {ep.path}",
            "parameters": parameters,
            "responses": {
                "200": {
                    "description": "Success",
                    "content": {
                        "application/json": {
                            "schema": response_schema,
                        },
                    },
                }
            },
            "x-source-file": ep.handler_file,
            "x-confidence": ep.confidence.value,
            "x-evidence": ep.evidence,
        }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": f"{project_name} API",
            "version": version,
            "x-generator": "map_project",
            "x-confidence": "inferred",
            "x-note": (
                "Generated by static analysis. "
                "x-confidence grades indicate extraction reliability."
            ),
        },
        "paths": paths,
        "components": {
            "schemas": schemas,
        },
        "x-semantic-graph": {
            "nodeCount": len(graph.get_nodes()),
            "edgeCount": len(graph.get_edges()),
        },
    }
