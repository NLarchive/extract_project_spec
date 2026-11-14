import json
from pathlib import Path

import jsonschema
import pytest

from analysis.semantic_graph import build_semantic_graph, export_graph_json
from parsers import js_parser, python_parser

FIXTURES = Path(__file__).parent / "fixtures" / "graph_contract"


def test_python_definition_ranges_include_decorators():
    source = (FIXTURES / "example.py").read_text(encoding="utf-8")
    defs = python_parser.parse(str(FIXTURES / "example.py"))
    for item in defs:
        assert item["start_line"] <= item["line"] <= item["end_line"]
        text = "\n".join(source.splitlines()[item["start_line"] - 1:item["end_line"]])
        assert item["name"] in text
        if item["name"] in {"decorated", "Widget", "method"}:
            assert text.lstrip().startswith("@decorate")


def test_javascript_definition_ranges_include_export():
    source = (FIXTURES / "example.js").read_text(encoding="utf-8")
    defs = js_parser.parse(str(FIXTURES / "example.js"))
    for item in defs:
        assert item["start_line"] <= item["line"] <= item["end_line"]
        text = "\n".join(source.splitlines()[item["start_line"] - 1:item["end_line"]])
        assert item["name"] in text
        if item["parent"] == "":
            assert text.startswith("export ")


def test_graph_schema_calls_and_order():
    report = python_parser.parse_report(str(FIXTURES / "example.py"))
    report.update(path="src/example.py", parser={"trust_level": "high", "module_name": "python"})
    graph = build_semantic_graph([report])
    data = export_graph_json(graph, "fixture")
    schema = json.loads(Path("graph.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)
    ids = {node["id"] for node in data["nodes"]}
    calls = [edge for edge in data["edges"] if edge["kind"] == "calls"]
    assert calls
    assert all(edge["source"] in ids and edge["file"] == "src/example.py" and edge["line"] > 0 for edge in calls)
    assert json.dumps(data) == json.dumps(export_graph_json(build_semantic_graph([report]), "fixture"))
    with pytest.raises(ValueError):
        build_semantic_graph([{**report, "path": "C:/absolute/example.py"}])


def test_javascript_arrow_and_repeated_call_sites_are_preserved():
    report = js_parser.parse_report(str(FIXTURES / "example.js"))
    report.update(path="example.js", parser={"trust_level": "high", "module_name": "js"})
    calls = [edge for edge in export_graph_json(build_semantic_graph([report]))["edges"] if edge["kind"] == "calls"]
    assert any(edge["source"].endswith(":arrow") and edge["line"] == 2 for edge in calls)
    assert any(edge["source"].endswith(":Widget.method") for edge in calls)


def test_distinct_call_sites_and_same_named_methods():
    source = """def target():\n    pass\nclass A:\n    def go(self):\n        target()\n        target()\nclass B:\n    def go(self):\n        target()\n"""
    report = python_parser._parse_impl(source, "sample.py")
    report.update(path="sample.py", parser={"trust_level": "high", "module_name": "python"})
    edges = [e for e in export_graph_json(build_semantic_graph([report]))["edges"] if e["kind"] == "calls"]
    assert {(e["source"].rsplit(":", 1)[-1], e["line"]) for e in edges} == {("A.go", 5), ("A.go", 6), ("B.go", 9)}
    assert all(e["confidence"] == "strong-inferred" for e in edges)


def test_no_duplicate_line_number_implementations():
    import ast
    for path in Path("parsers").glob("*_parser.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "_lineno" for node in ast.walk(tree)), path


def test_typescript_exported_definition_ranges_and_call_sites():
    path = FIXTURES / "example.ts"
    source = path.read_text(encoding="utf-8").splitlines()
    report = js_parser.parse_report(str(path))
    defs = {item["name"]: item for item in report["defs"]}
    assert set(defs) >= {"handler", "helper", "Service", "run"}
    for item in defs.values():
        assert item["start_line"] <= item["line"] <= item["end_line"]
        text = "\n".join(source[item["start_line"] - 1:item["end_line"]])
        assert item["name"] in text
        assert text.rstrip().endswith(("}", ";"))
        if not item["parent"]:
            assert text.startswith("export ")
    report.update(path="src/example.ts", parser={"trust_level": "high", "module_name": "js"})
    calls = [e for e in export_graph_json(build_semantic_graph([report]))["edges"] if e["kind"] == "calls"]
    assert {(e["source"].split(":")[-1], e["line"]) for e in calls} == {("handler", 2), ("Service.run", 9)}


def test_cli_graph_repeated_scans_are_byte_identical(tmp_path):
    import subprocess
    import sys
    root = Path(__file__).resolve().parents[1]
    graphs = []
    for index in (1, 2):
        graph = tmp_path / f"graph-{index}.json"
        subprocess.run([sys.executable, str(root / "app.py"), "--root", str(FIXTURES.resolve()),
                        "--output", str(tmp_path / f"spec-{index}.md"), "--graph-json", str(graph)],
                       cwd=root, check=True, capture_output=True)
        graphs.append(graph.read_bytes())
    assert graphs[0] == graphs[1]
    assert b"\r" not in graphs[0]
    jsonschema.validate(json.loads(graphs[0]), json.loads((root / "graph.schema.json").read_text(encoding="utf-8")))


def test_export_removes_scan_root_from_evidence():
    root = str(Path.cwd())
    report = {"path": "example.py", "defs": [], "calls": [], "file_summary": f"Generated from {root}/example.py", "parser": {}}
    data = export_graph_json(build_semantic_graph([report], root=root))
    assert root not in json.dumps(data)
    assert "[project]" in data["nodes"][0]["evidence"]


def test_python_unresolved_and_module_calls_are_retained():
    source = """startup()\ndef outer(value=build_default()):\n    unknown()\n    def inner():\n        missing()\n    return inner()\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    found = {(item["callee"], item["line"], item["reason"]) for item in data["unresolved_calls"]}
    assert {("startup", 1, "module_scope"), ("build_default", 2, "module_scope"),
            ("unknown", 3, "unresolved_callee"), ("missing", 5, "unresolved_callee")} <= found
    schema = json.loads(Path("graph.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)
    assert all(edge["source"] in {n["id"] for n in data["nodes"]} for edge in data["edges"])


def test_javascript_module_and_unknown_calls_are_retained(tmp_path):
    path = tmp_path / "sample.js"
    path.write_text("startup();\nexport const f = () => {\n  console.log('hi');\n  missing();\n};\n", encoding="utf-8")
    report = js_parser.parse_report(str(path))
    report.update(path="sample.js", parser={"trust_level": "high", "module_name": "js"})
    data = export_graph_json(build_semantic_graph([report]))
    found = {(item["callee"], item["line"], item["reason"]) for item in data["unresolved_calls"]}
    assert {("startup", 1, "module_scope"), ("console.log", 3, "unresolved_callee"),
            ("missing", 4, "unresolved_callee")} <= found


def test_export_redacts_absolute_paths_but_keeps_url_routes():
    from analysis.semantic_graph import SemanticGraph, SemanticNode, NodeKind, make_node_id
    graph = SemanticGraph()
    graph.add_node(SemanticNode(id=make_node_id(NodeKind.FILE, "src/a.py"), kind=NodeKind.FILE,
        name="a.py", file="src/a.py", line=0, parser="python", trust_level="high", confidence=1,
        evidence=r"C:\Users\sample\secret.txt source:/home/sample/private file:///opt/private https://example.org/a/b"))
    route_id = make_node_id(NodeKind.ROUTE, "src/a.py", "GET:/api/items")
    graph.add_node(SemanticNode(id=route_id, kind=NodeKind.ROUTE, name="GET /api/items", file="src/a.py",
        line=1, parser="python", trust_level="high", confidence=1, properties={"path": "/api/items"}))
    data = export_graph_json(graph)
    node = next(n for n in data["nodes"] if n["kind"] == "file")
    assert "C:" not in node["evidence"] and "/home/" not in node["evidence"] and "file://" not in node["evidence"]
    assert "https://example.org/a/b" in node["evidence"]
    route = next(n for n in data["nodes"] if n["kind"] == "route")
    assert route["name"] == "GET /api/items" and route["path"] == "/api/items"
    jsonschema.validate(data, json.loads(Path("graph.schema.json").read_text(encoding="utf-8")))


def test_non_callable_name_is_not_resolved_as_call_target():
    source = """MISSING = 3\ndef caller():\n    MISSING()\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    assert not [edge for edge in data["edges"] if edge["kind"] == "calls"]
    assert any(item["callee"] == "MISSING" and item["reason"] == "unresolved_callee" for item in data["unresolved_calls"])


def test_repeated_declarations_have_distinct_nodes_and_caller_edges():
    source = """def target():\n    pass\ndef same():\n    target()\ndef same():\n    target()\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    same = [n for n in data["nodes"] if n["name"] == "same"]
    assert len(same) == 2 and len({n["id"] for n in same}) == 2
    calls = [e for e in data["edges"] if e["kind"] == "calls"]
    assert {e["source"] for e in calls} == {n["id"] for n in same}
    assert {e["line"] for e in calls} == {4, 6}


def test_nested_python_definitions_and_caller_ranges():
    source = """def target():\n    pass\ndef outer():\n    @decorate\n    async def inner():\n        target()\n    class Nested:\n        def method(self):\n            target()\n    return inner()\n"""
    report = python_parser._parse_impl(source, "example.py")
    defs = {(d["parent"], d["name"]): d for d in report["defs"]}
    assert defs[("outer", "inner")]["start_line"] == 4
    assert defs[("outer", "inner")]["end_line"] == 6
    assert defs[("outer", "Nested")]["end_line"] == 9
    assert defs[("outer.Nested", "method")]["end_line"] == 9
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    calls = {(e["source"].rsplit(":", 1)[-1], e["line"]) for e in data["edges"] if e["kind"] == "calls"}
    assert {("outer.inner", 6), ("outer.Nested.method", 9)} <= calls



def test_nested_definitions_do_not_pollute_file_flow():
    from scanner.report_normalize import infer_flow
    report = python_parser._parse_impl("def outer():\n    def load_private():\n        pass\n    return load_private()\n", "example.py")
    assert any(item["name"] == "load_private" for item in report["defs"])
    assert not any("load_private" in stage["signals"] for stage in infer_flow(report["defs"]))


def test_nested_javascript_symbols_and_callers(tmp_path):
    path = tmp_path / "nested.js"
    path.write_text("function target() {}\nexport function outer() {\n  const inner = () => {\n    target();\n  };\n  function nested() {\n    target();\n  }\n}\n", encoding="utf-8")
    report = js_parser.parse_report(str(path))
    defs = {(item["parent"], item["name"]): item for item in report["defs"]}
    assert defs[("outer", "inner")]["start_line"] == 3 and defs[("outer", "inner")]["end_line"] == 5
    assert defs[("outer", "nested")]["start_line"] == 6 and defs[("outer", "nested")]["end_line"] == 8
    report.update(path="nested.js", parser={"trust_level": "high", "module_name": "js"})
    data = export_graph_json(build_semantic_graph([report]))
    calls = {(edge["source"].split(":")[-1], edge["line"]) for edge in data["edges"] if edge["kind"] == "calls"}
    assert {("outer.inner", 4), ("outer.nested", 7)} <= calls


def test_duplicate_classes_and_nested_functions_link_to_their_actual_parents():
    source = """def outer():\n    def inner():\n        pass\nclass A:\n    def run(self):\n        pass\nclass A:\n    def run(self):\n        pass\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    nodes = export_graph_json(build_semantic_graph([report]))["nodes"]
    lookup = {(node["name"], node["line"]): node for node in nodes}
    assert lookup[("inner", 2)]["parentId"] == lookup[("outer", 1)]["id"]
    assert lookup[("run", 5)]["parentId"] == lookup[("A", 4)]["id"]
    assert lookup[("run", 8)]["parentId"] == lookup[("A", 7)]["id"]


def test_ambiguous_targets_are_retained_without_false_edges():
    source = """class A:\n    def target(self):\n        pass\n    def run(self):\n        self.target()\nclass B:\n    def target(self):\n        pass\n\ndef caller():\n    target()\n\ndef target():\n    pass\n\ndef target():\n    pass\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    calls = [edge for edge in data["edges"] if edge["kind"] == "calls"]
    assert any(edge["source"].endswith("A.run") and edge["target"].endswith("A.target") for edge in calls)
    assert any(call["callee"] == "target" and call["reason"] == "ambiguous_callee" for call in data["unresolved_calls"])
    jsonschema.validate(data, json.loads(Path("graph.schema.json").read_text(encoding="utf-8")))


def test_dynamic_calls_are_not_misrepresented_as_name_matches():
    source = """def key():\n    pass\ndef caller(registry):\n    registry[key]()\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    assert any(item["callee"] == "registry[key]" and item["reason"] == "dynamic_callee" for item in data["unresolved_calls"])
    assert not [edge for edge in data["edges"] if edge["kind"] == "calls"]


def test_parenthesized_decorator_start_includes_at_sign():
    source = "@(\n  decorate\n)\ndef f():\n    pass\n"
    item = python_parser._parse_impl(source, "example.py")["defs"][0]
    assert item["start_line"] == 1 and item["line"] == 4 and item["end_line"] == 5
    assert source.splitlines()[item["start_line"] - 1].startswith("@")


def test_deeply_nested_javascript_calls_are_not_silently_dropped(tmp_path):
    path = tmp_path / "deep.js"
    source = "function target() {}\nfunction caller() {\n" + "if (true) {\n" * 50 + "target();\n" + "}\n" * 50 + "}\n"
    path.write_text(source, encoding="utf-8")
    report = js_parser.parse_report(str(path))
    report.update(path="deep.js", parser={"trust_level": "high", "module_name": "js"})
    data = export_graph_json(build_semantic_graph([report]))
    assert any(e["kind"] == "calls" and e["line"] == 53 for e in data["edges"])


def test_same_line_call_sites_keep_distinct_columns():
    source = "def target():\n    pass\ndef caller():\n    target(); target()\n"
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    calls = [edge for edge in data["edges"] if edge["kind"] == "calls"]
    assert len(calls) == 2 and {edge["line"] for edge in calls} == {4}
    assert len({edge["column"] for edge in calls}) == 2


def test_javascript_same_line_calls_keep_distinct_columns(tmp_path):
    path = tmp_path / "calls.js"
    path.write_text("function target() {}\nfunction caller() { target(); target(); }\n", encoding="utf-8")
    report = js_parser.parse_report(str(path))
    report.update(path="calls.js", parser={"trust_level": "high", "module_name": "js"})
    data = export_graph_json(build_semantic_graph([report]))
    calls = [edge for edge in data["edges"] if edge["kind"] == "calls"]
    assert len(calls) == 2 and len({edge["column"] for edge in calls}) == 2


def _snapshot_fixture_graph():
    report = python_parser._parse_impl("def handler():\n    return helper()\n\ndef helper():\n    return 1\n", "service.py")
    report.update(path="service.py", parser={"trust_level": "high", "module_name": "python", "confidence": 0.9},
                  apis=[{"method": "GET", "path": "/items/{id}", "kind": "route", "handler": "handler"}])
    return build_semantic_graph([report])


def test_graph_export_snapshot(snapshot):
    graph = export_graph_json(_snapshot_fixture_graph(), "fixture")
    assert graph == snapshot


def test_openapi_export_snapshot(snapshot):
    from analysis.semantic_graph import build_openapi_31
    output = build_openapi_31(_snapshot_fixture_graph(), "fixture")
    assert "/items/{id}" in output["paths"]
    assert output == snapshot


def test_published_graph_schema_version_is_immutable():
    import hashlib
    schema = json.loads(Path("graph.schema.json").read_text(encoding="utf-8"))
    version = schema["properties"]["schema_version"]["const"]
    # Published versions are immutable: add a new version and digest when changing the schema.
    published = {"1.0": "bdd1994ec2f4fb90fff3a63f3e1258d984cbd3fde29314a84271fbfa8597b79d"}
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert hashlib.sha256(canonical).hexdigest() == published[version]


def test_nested_computed_call_targets_remain_dynamic(tmp_path):
    path = tmp_path / "dynamic.js"
    path.write_text("function target() {}\nfunction caller(obj, key) { obj[key].target(); }\n", encoding="utf-8")
    report = js_parser.parse_report(str(path))
    report.update(path="dynamic.js", parser={"trust_level": "high", "module_name": "js"})
    data = export_graph_json(build_semantic_graph([report]))
    assert any(item["reason"] == "dynamic_callee" and item["line"] == 2 for item in data["unresolved_calls"])
    assert not [edge for edge in data["edges"] if edge["kind"] == "calls"]


@pytest.mark.parametrize("absolute", ["/資料/秘密", "/$HOME/private", "/(private)/secret", "/@tenant/%secret", "file:///var/private", "//server/share/private", "/", r"\\server\share\private", "C:/Users/test/private"])
def test_adversarial_absolute_paths_are_redacted(absolute):
    from analysis.semantic_graph import SemanticGraph, SemanticNode, NodeKind
    graph = SemanticGraph()
    graph.add_node(SemanticNode(id="file:src/a.py", kind=NodeKind.FILE, name="a.py", file="src/a.py", line=0,
                               parser="python", trust_level="high", confidence=1, evidence=f"path: {absolute}"))
    evidence = export_graph_json(graph)["nodes"][0]["evidence"]
    assert absolute not in evidence
    assert "[absolute-path]" in evidence


def test_path_redaction_preserves_distinct_ids_and_edge_references():
    from analysis.semantic_graph import SemanticGraph, SemanticNode, SemanticEdge, NodeKind, EdgeKind, Confidence
    graph = SemanticGraph()
    for ident in ("function:src/a.py:/private/one", "function:src/a.py:/private/two"):
        graph.add_node(SemanticNode(id=ident, kind=NodeKind.FUNCTION, name="f", file="src/a.py", line=1,
                                    parser="python", trust_level="high", confidence=1))
    graph.add_edge(SemanticEdge(source_id="function:src/a.py:/private/one", target_id="function:src/a.py:/private/two",
                                kind=EdgeKind.CALLS, confidence=Confidence.STRONG, direct=True, source_line=1))
    data = export_graph_json(graph)
    ids = {node["id"] for node in data["nodes"]}
    assert len(ids) == 2
    assert data["edges"][0]["source"] in ids and data["edges"][0]["target"] in ids
    assert all("/private/" not in ident for ident in ids)


def test_graph_preserves_zero_parser_confidence():
    report = {"path": "broken.js", "defs": [], "calls": [], "parser": {"trust_level": "low", "confidence": 0.0},
              "apis": [{"kind": "route", "method": "GET", "path": "/health"}]}
    nodes = export_graph_json(build_semantic_graph([report]))["nodes"]
    assert {node["kind"] for node in nodes} == {"file", "route"}
    assert all(node["confidence"] == 0.0 for node in nodes)


def test_unbound_receivers_and_bare_method_names_do_not_create_false_calls():
    source = """class A:\n    def target(self):\n        pass\nclass B:\n    def run(self, obj):\n        self.target()\n        obj.target()\n        target()\n"""
    report = python_parser._parse_impl(source, "example.py")
    report.update(path="example.py", parser={"trust_level": "high", "module_name": "python"})
    data = export_graph_json(build_semantic_graph([report]))
    assert not [edge for edge in data["edges"] if edge["kind"] == "calls"]
    assert {call["line"] for call in data["unresolved_calls"] if call["reason"] == "unresolved_callee"} == {6, 7, 8}


def test_call_columns_are_unicode_code_points_in_python_and_javascript(tmp_path):
    pyline = 'def caller(): "é😀"; target()'
    report = python_parser._parse_impl('def target(): pass\n' + pyline + '\n', 'sample.py')
    call = next(item for item in report['calls'] if item['callee'] == 'target')
    assert call['column'] == pyline.index('target()')
    jsline = 'function caller() { const name = "é😀"; target(); }'
    path = tmp_path / 'sample.js'
    path.write_text('function target() {}\n' + jsline + '\n', encoding='utf-8')
    call = next(item for item in js_parser.parse_report(str(path))['calls'] if item['callee'] == 'target')
    assert call['column'] == jsline.index('target()')


def test_html_graph_failure_is_visible_and_fallback_payload_is_valid(monkeypatch):
    import re
    import analysis.semantic_graph as semantic_graph
    from reporting.html_report import render_html_report
    from scanner.report_contracts import SectionBundle
    def broken(*args, **kwargs):
        raise RuntimeError("private details")
    monkeypatch.setattr(semantic_graph, "build_semantic_graph", broken)
    bundle = SectionBundle("fixture", "", ".", [], [], [], [], [], [], [])
    html = render_html_report(bundle)
    assert 'role="alert"' in html and "could not be generated" in html
    assert "private details" not in html
    payload = json.loads(re.search(r'<script id="graph-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    jsonschema.validate(payload, json.loads(Path("graph.schema.json").read_text(encoding="utf-8")))


def test_graph_export_rejects_invalid_paths_and_broken_call_edges():
    from analysis.semantic_graph import SemanticGraph, SemanticNode, SemanticEdge, NodeKind, EdgeKind, Confidence
    with pytest.raises(ValueError, match="project-relative"):
        build_semantic_graph([("", {"defs": []})])
    graph = SemanticGraph()
    graph.add_node(SemanticNode(id="file:absolute", kind=NodeKind.FILE, name="a.py", file="/private/a.py", line=0,
                                parser="python", trust_level="high", confidence=1))
    with pytest.raises(ValueError, match="POSIX-relative"):
        export_graph_json(graph)
    graph = SemanticGraph()
    graph.add_node(SemanticNode(id="file:a.py", kind=NodeKind.FILE, name="a.py", file="a.py", line=0,
                                parser="python", trust_level="high", confidence=1))
    graph.add_edge(SemanticEdge(source_id="file:a.py", target_id="missing", kind=EdgeKind.CALLS,
                                confidence=Confidence.WEAK, direct=True, source_line=1))
    with pytest.raises(ValueError, match="existing nodes"):
        export_graph_json(graph)


def test_scan_api_exposes_schema_valid_graph_and_openapi_with_confidence_filter(tmp_path, monkeypatch):
    import api_server
    high = python_parser._parse_impl("def handler():\n    pass\n", "high.py")
    high.update(path="high.py", parser={"confidence": 0.9, "trust_level": "high", "module_name": "python"},
                apis=[{"kind": "route", "method": "GET", "path": "/items"}])
    low = python_parser._parse_impl("def hidden():\n    pass\n", "low.py")
    low.update(path="low.py", parser={"confidence": 0.2, "trust_level": "low", "module_name": "python"})
    monkeypatch.setenv("MAP_PROJECT_ALLOWED_ROOT", str(tmp_path))
    monkeypatch.setattr(api_server, "_collect_file_reports", lambda *args, **kwargs: [high, low])
    result = api_server.scan_project_handler({"min_confidence": ["0.7"]},
        {"root": str(tmp_path), "include_graph": True, "include_openapi": True,
         "include_structure": False, "include_exposure": False})
    jsonschema.validate(result["graph"], json.loads(Path("graph.schema.json").read_text(encoding="utf-8")))
    assert {node["file"] for node in result["graph"]["nodes"]} == {"high.py"}
    assert "/items" in result["openapi"]["paths"]


def test_dedicated_graph_and_openapi_endpoints_reuse_schema_and_filter(tmp_path, monkeypatch):
    import api_server
    high = python_parser._parse_impl("def handler(): pass\n", "high.py")
    high.update(path="high.py", parser={"confidence": 0.9, "trust_level": "high", "module_name": "python"},
                apis=[{"kind": "route", "method": "GET", "path": "/items"}])
    low = python_parser._parse_impl("def hidden(): pass\n", "low.py")
    low.update(path="low.py", parser={"confidence": 0.1, "trust_level": "low", "module_name": "python"})
    monkeypatch.setenv("MAP_PROJECT_ALLOWED_ROOT", str(tmp_path))
    monkeypatch.setattr(api_server, "_collect_file_reports", lambda *args, **kwargs: [high, low])
    query = {"min_confidence": ["0.7"]}
    body = {"root": str(tmp_path)}
    graph = api_server.graph_export_handler(query, body)
    published = json.loads(Path("graph.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(graph, published)
    assert {node["file"] for node in graph["nodes"]} == {"high.py"}
    assert "/items" in api_server.project_openapi_handler(query, body)["paths"]
    contract = api_server.build_service_openapi()
    assert contract["components"]["schemas"]["SemanticGraph"] == published
    assert contract["paths"]["/api/graph"]["post"]["responses"]["200"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/SemanticGraph"}
    with pytest.raises(ValueError, match="response exceeds"):
        api_server.graph_export_handler(query, {**body, "max_response_bytes": 1})
    for invalid in (0, True, api_server._MAX_RESPONSE_BYTES + 1):
        with pytest.raises(ValueError, match="max_response_bytes"):
            api_server.project_openapi_handler(query, {**body, "max_response_bytes": invalid})


def test_dedicated_export_endpoints_over_http(tmp_path, monkeypatch):
    from http.client import HTTPConnection
    import threading
    import api_server
    (tmp_path / "service.py").write_text("def handler():\n    return 1\n", encoding="utf-8")
    monkeypatch.setenv("MAP_PROJECT_ALLOWED_ROOT", str(tmp_path))
    server = api_server.ThreadingHTTPServer(("127.0.0.1", 0), api_server.ApiRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        for path in ("/api/graph", "/api/openapi"):
            connection.request("POST", path, body=json.dumps({"root": str(tmp_path)}), headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            payload = json.loads(response.read())
            assert response.status == 200
            if path == "/api/graph":
                jsonschema.validate(payload, json.loads(Path("graph.schema.json").read_text(encoding="utf-8")))
            else:
                assert payload["openapi"].startswith("3.1")
        connection.request("POST", "/api/graph", body=json.dumps({"root": str(tmp_path), "max_response_bytes": 1}), headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        assert response.status == 400 and json.loads(response.read())["error"] == "bad-request"
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
