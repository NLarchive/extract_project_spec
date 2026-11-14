"""HTML report rendering — fully self-contained, no dependency on app."""

from __future__ import annotations

import html
import json
import re
from typing import Any, Dict, List

import reporting.markdown_sections as _markdown_sections
from scanner.report_contracts import SectionBundle
from scanner.version import VERSION


def _slugify(text: str) -> str:
    """Return a stable anchor-friendly slug for headings and file ids."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def _html_badge(parser_meta: Dict[str, Any]) -> str:
    """Render a trust badge for the HTML report."""
    trust_level = html.escape(str(parser_meta.get("trust_level") or "unknown"))
    confidence = parser_meta.get("confidence")
    confidence_text = f"{confidence:.2f}" if isinstance(confidence, (int, float)) else "n/a"
    return (
        f'<span class="trust-badge trust-{trust_level}">'
        f"{trust_level} \u00b7 {confidence_text}"
        "</span>"
    )


def _trust_badge_prefix(parser_meta: Dict[str, Any]) -> str:
    """Return an inline trust badge prefix for non-high-confidence parsers."""
    return _markdown_sections.trust_badge_prefix(parser_meta)


def render_html_report(bundle: SectionBundle) -> str:
    """Render a self-contained HTML report for structure, trust, relations, and flow."""
    project_name = bundle.project_name
    generated_at = bundle.generated_at
    root = bundle.root
    folder_lines = bundle.folder_lines
    file_reports = bundle.file_reports
    parser_trust_lines = bundle.parser_trust_lines
    relation_lines = bundle.relation_lines
    flow_lines = bundle.flow_lines
    api_lines = bundle.api_lines
    exposure_lines = bundle.exposure_lines

    nav_items = [
        ("folder-structure", "Folder structure"),
        ("file-structures", "File structures"),
        ("parser-trust", "Parser trust"),
        ("relations-structure", "Relations"),
        ("flow-structure", "Flow"),
        ("api-endpoints", "API"),
    ]
    if exposure_lines:
        nav_items.append(("feature-exposure", "Feature exposure"))
    nav_items.extend(
        [
            ("semantic-graph", "Semantic graph"),
            ("api-explorer", "API explorer"),
        ]
    )

    nav_html = "".join(
        f'<a href="#{anchor}">{html.escape(label)}</a>' for anchor, label in nav_items
    )

    folder_html = "".join(
        f"<li><code>{html.escape(line)}</code></li>" for line in folder_lines
    )

    graph_error = False
    try:
        from analysis.semantic_graph import build_openapi_31 as _build_openapi_31  # noqa: PLC0415
        from analysis.semantic_graph import build_semantic_graph as _build_semantic_graph  # noqa: PLC0415
        from analysis.semantic_graph import export_graph_json as _export_graph_json  # noqa: PLC0415

        semantic_graph = _build_semantic_graph(file_reports, root=root)
        graph_payload = _export_graph_json(semantic_graph, project_name=project_name)
        openapi_payload = _build_openapi_31(semantic_graph, project_name=project_name)
    except Exception:  # noqa: BLE001
        graph_error = True
        graph_payload: Dict[str, Any] = {
            "schemaVersion": "1.0",
            "schema_version": "1.0",
            "project": project_name,
            "meta": {"nodeCount": 0, "edgeCount": 0, "nodeKinds": {}, "edgeKinds": {}},
            "nodes": [],
            "edges": [],
            "unresolved_calls": [],
        }
        openapi_payload: Dict[str, Any] = {
            "openapi": "3.1.0",
            "info": {"title": f"{project_name} API", "version": VERSION},
            "paths": {},
            "components": {"schemas": {}},
        }

    graph_json = json.dumps(graph_payload, ensure_ascii=False).replace("<", "\\u003c")
    openapi_json = json.dumps(openapi_payload, ensure_ascii=False).replace("<", "\\u003c")

    file_cards: List[str] = []
    for report in file_reports:
        rel_path = str(report.get("path") or "")
        parser_meta = dict(report.get("parser") or {})
        file_anchor = f"file-{_slugify(rel_path)}"
        file_summary = html.escape(report.get("file_summary") or "")
        defs_html: List[str] = []
        for entry in report.get("defs") or []:
            signature = html.escape(entry.get("signature") or entry.get("name") or "")
            doc = html.escape(entry.get("docstring") or "")
            entry_type = html.escape(entry.get("type") or "item")
            prefix = html.escape(_trust_badge_prefix(parser_meta).strip())
            line_bits: List[str] = []
            if prefix:
                line_bits.append(f'<span class="inline-prefix">{prefix}</span>')
            line_bits.append(f'<span class="entry-type">[{entry_type}]</span>')
            line_bits.append(f"<code>{signature}</code>")
            if doc:
                line_bits.append(f'<span class="entry-doc">{doc}</span>')
            defs_html.append(f"<li>{' '.join(line_bits)}</li>")

        file_cards.append(
            "".join(
                [
                    f'<article class="file-card" id="{file_anchor}">',
                    '<header class="file-card-header">',
                    f"<h3>{html.escape(rel_path)}</h3>",
                    _html_badge(parser_meta),
                    "</header>",
                    f'<p class="file-parser">'
                    f'{html.escape(str(parser_meta.get("module_name") or "unknown"))} '
                    f'\u00b7 {html.escape(str(parser_meta.get("parser_mode") or "unknown"))}</p>',
                    f'<p class="file-summary">'
                    f'{file_summary or "No top-level file docstring detected"}</p>',
                    '<ul class="entry-list">'
                    f'{"".join(defs_html) or "<li>No extractable definitions</li>"}</ul>',
                    "</article>",
                ]
            )
        )

    def _section_pre(section_id: str, title: str, lines: List[str]) -> str:
        body = html.escape("\n".join(lines)) if lines else "(no data)"
        return (
            f'<section id="{section_id}"><h2>{html.escape(title)}</h2>'
            f"<pre>{body}</pre></section>"
        )

    exposure_html = ""
    if exposure_lines:
        exposure_html = _section_pre("feature-exposure", "Feature exposure", exposure_lines)

    graph_section_html = (
        '<section id="semantic-graph">'
        "<h2>Semantic graph</h2>"
        + ('<p role="alert">The semantic graph and API explorer could not be generated.</p>' if graph_error else "")
        + '<div class="graph-toolbar">'
        '<label>Min confidence <input id="graph-confidence" type="range" min="0" max="1" step="0.01" value="0"></label>'
        '<label>Kind <select id="graph-kind"><option value="">All kinds</option></select></label>'
        '<label>File type <select id="graph-filetype"><option value="">All file types</option></select></label>'
        "</div>"
        '<div class="graph-layout">'
        '<div class="graph-canvas"><svg id="graph-svg" viewBox="0 0 1200 720" aria-label="Semantic graph visualization">'
        '<g id="graph-panzoom"><g id="graph-links"></g><g id="graph-nodes"></g></g></svg></div>'
        '<aside class="graph-details" id="graph-details"><strong>Node details</strong>'
        "<p>Select a node to inspect confidence, file, kind, and dependencies.</p></aside>"
        "</div>"
        "</section>"
    )

    api_explorer_html = (
        '<section id="api-explorer">'
        "<h2>API explorer</h2>"
        '<div class="api-layout">'
        '<div class="api-list" id="api-list"></div>'
        '<aside class="api-details" id="api-details"><strong>Endpoint details</strong>'
        "<p>Select a path to inspect its OpenAPI operation.</p></aside>"
        "</div>"
        "</section>"
    )

    report_script = f"""
<script id=\"graph-data\" type=\"application/json\">{graph_json}</script>
<script id=\"openapi-data\" type=\"application/json\">{openapi_json}</script>
<script>
(function() {{
    const graphData = JSON.parse(document.getElementById('graph-data').textContent);
    const openapiData = JSON.parse(document.getElementById('openapi-data').textContent);
    const nodes = Array.isArray(graphData.nodes) ? graphData.nodes.slice() : [];
    const edges = Array.isArray(graphData.edges) ? graphData.edges.slice() : [];
    const nodeById = new Map(nodes.map((node) => [node.id, node]));
    const outgoing = new Map();
    const incoming = new Map();
    for (const edge of edges) {{
        if (!outgoing.has(edge.source)) outgoing.set(edge.source, []);
        if (!incoming.has(edge.target)) incoming.set(edge.target, []);
        outgoing.get(edge.source).push(edge);
        incoming.get(edge.target).push(edge);
    }}

    const kindSelect = document.getElementById('graph-kind');
    const fileSelect = document.getElementById('graph-filetype');
    const confidenceInput = document.getElementById('graph-confidence');
    const graphSvg = document.getElementById('graph-svg');
    const graphLinks = document.getElementById('graph-links');
    const graphNodes = document.getElementById('graph-nodes');
    const graphDetails = document.getElementById('graph-details');
    const apiList = document.getElementById('api-list');
    const apiDetails = document.getElementById('api-details');

    const kinds = Array.from(new Set(nodes.map((node) => node.kind).filter(Boolean))).sort();
    for (const kind of kinds) {{
        const option = document.createElement('option');
        option.value = kind;
        option.textContent = kind;
        kindSelect.appendChild(option);
    }}
    const fileTypes = Array.from(new Set(nodes.map((node) => {{
        const file = node.file || '';
        const index = file.lastIndexOf('.');
        return index >= 0 ? file.slice(index).toLowerCase() : '(none)';
    }}))).sort();
    for (const fileType of fileTypes) {{
        const option = document.createElement('option');
        option.value = fileType;
        option.textContent = fileType;
        fileSelect.appendChild(option);
    }}

    const state = {{
        translateX: 0,
        translateY: 0,
        scale: 1,
        dragging: false,
        dragStartX: 0,
        dragStartY: 0,
        selectedId: null,
    }};

    function fileTypeOf(node) {{
        const file = node.file || '';
        const index = file.lastIndexOf('.');
        return index >= 0 ? file.slice(index).toLowerCase() : '(none)';
    }}

    function matchesFilters(node) {{
        const minimum = parseFloat(confidenceInput.value || '0');
        if ((Number(node.confidence) || 0) < minimum) return false;
        if (kindSelect.value && node.kind !== kindSelect.value) return false;
        if (fileSelect.value && fileTypeOf(node) !== fileSelect.value) return false;
        return true;
    }}

    function layout(filteredNodes, filteredEdges) {{
        if (!filteredNodes.length) return {{ nodes: new Map(), edges: [] }};
        const positions = new Map();
        const centerX = 600;
        const centerY = 360;
        const radius = Math.max(180, Math.min(300, 80 + filteredNodes.length * 12));
        filteredNodes.forEach((node, index) => {{
            const angle = (index / Math.max(1, filteredNodes.length)) * Math.PI * 2;
            positions.set(node.id, {{
                x: centerX + Math.cos(angle) * radius,
                y: centerY + Math.sin(angle) * radius,
                vx: 0,
                vy: 0,
            }});
        }});
        const nodeSet = new Set(filteredNodes.map((node) => node.id));
        const visibleEdges = filteredEdges.filter((edge) => nodeSet.has(edge.source) && nodeSet.has(edge.target));
        for (let step = 0; step < 90; step += 1) {{
            for (let i = 0; i < filteredNodes.length; i += 1) {{
                const left = positions.get(filteredNodes[i].id);
                for (let j = i + 1; j < filteredNodes.length; j += 1) {{
                    const right = positions.get(filteredNodes[j].id);
                    const dx = left.x - right.x;
                    const dy = left.y - right.y;
                    const distance = Math.max(24, Math.sqrt(dx * dx + dy * dy));
                    const force = 1800 / (distance * distance);
                    const fx = (dx / distance) * force;
                    const fy = (dy / distance) * force;
                    left.vx += fx;
                    left.vy += fy;
                    right.vx -= fx;
                    right.vy -= fy;
                }}
            }}
            for (const edge of visibleEdges) {{
                const source = positions.get(edge.source);
                const target = positions.get(edge.target);
                if (!source || !target) continue;
                const dx = target.x - source.x;
                const dy = target.y - source.y;
                const distance = Math.max(16, Math.sqrt(dx * dx + dy * dy));
                const force = (distance - 150) * 0.003;
                const fx = (dx / distance) * force;
                const fy = (dy / distance) * force;
                source.vx += fx;
                source.vy += fy;
                target.vx -= fx;
                target.vy -= fy;
            }}
            for (const node of filteredNodes) {{
                const point = positions.get(node.id);
                point.vx *= 0.78;
                point.vy *= 0.78;
                point.x = Math.min(1140, Math.max(60, point.x + point.vx));
                point.y = Math.min(660, Math.max(60, point.y + point.vy));
            }}
        }}
        return {{ nodes: positions, edges: visibleEdges }};
    }}

    function nodeLabel(node) {{
        return node.name || node.id;
    }}

    function renderGraph() {{
        const filteredNodes = nodes.filter(matchesFilters);
        const filteredEdges = edges.filter((edge) => nodeById.has(edge.source) && nodeById.has(edge.target));
        const {{ nodes: positions, edges: visibleEdges }} = layout(filteredNodes, filteredEdges);

        graphLinks.innerHTML = '';
        graphNodes.innerHTML = '';

        for (const edge of visibleEdges) {{
            const source = positions.get(edge.source);
            const target = positions.get(edge.target);
            if (!source || !target) continue;
            const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
            line.setAttribute('x1', source.x);
            line.setAttribute('y1', source.y);
            line.setAttribute('x2', target.x);
            line.setAttribute('y2', target.y);
            line.setAttribute('class', 'graph-edge');
            graphLinks.appendChild(line);
        }}

        for (const node of filteredNodes) {{
            const point = positions.get(node.id);
            if (!point) continue;
            const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
            group.setAttribute('class', 'graph-node');
            group.setAttribute('data-id', node.id);
            group.setAttribute('transform', `translate(${{point.x}}, ${{point.y}})`);
            const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
            circle.setAttribute('r', String(node.kind === 'file' ? 14 : 11));
            circle.setAttribute('class', `graph-node-circle kind-${{node.kind.replace(/[^a-z0-9]+/g, '-')}}`);
            group.appendChild(circle);
            const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            text.setAttribute('y', '26');
            text.setAttribute('text-anchor', 'middle');
            text.setAttribute('class', 'graph-node-label');
            text.textContent = nodeLabel(node);
            group.appendChild(text);
            group.addEventListener('click', () => selectNode(node.id));
            graphNodes.appendChild(group);
        }}

        if (state.selectedId && !positions.has(state.selectedId)) {{
            state.selectedId = null;
        }}
        if (state.selectedId) {{
            selectNode(state.selectedId, true);
        }} else if (filteredNodes.length) {{
            selectNode(filteredNodes[0].id, true);
        }} else {{
            graphDetails.innerHTML = '<strong>Node details</strong><p>No nodes match the current filters.</p>';
        }}

        applyViewport();
    }}

    function selectNode(nodeId, preserve = false) {{
        const node = nodeById.get(nodeId);
        if (!node) return;
        state.selectedId = nodeId;
        const deps = (outgoing.get(nodeId) || []).map((edge) => nodeById.get(edge.target)).filter(Boolean);
        const parents = (incoming.get(nodeId) || []).map((edge) => nodeById.get(edge.source)).filter(Boolean);
        graphDetails.innerHTML = `
            <strong>${{node.name || node.id}}</strong>
            <p>Kind: ${{node.kind}}<br>File: ${{node.file || 'n/a'}}<br>Confidence: ${{Number(node.confidence || 0).toFixed(2)}}<br>Parser: ${{node.parser || 'unknown'}}</p>
            <p>Evidence: ${{node.evidence || 'n/a'}}</p>
            <p>Outgoing</p><ul>${{deps.length ? deps.map((dep) => `<li>${{dep.name || dep.id}}</li>`).join('') : '<li>None</li>'}}</ul>
            <p>Incoming</p><ul>${{parents.length ? parents.map((parent) => `<li>${{parent.name || parent.id}}</li>`).join('') : '<li>None</li>'}}</ul>
        `;
        if (!preserve) renderGraph();
    }}

    function applyViewport() {{
        const layer = document.getElementById('graph-panzoom');
        layer.setAttribute('transform', `translate(${{state.translateX}}, ${{state.translateY}}) scale(${{state.scale}})`);
    }}

    graphSvg.addEventListener('wheel', (event) => {{
        event.preventDefault();
        const delta = event.deltaY > 0 ? 0.92 : 1.08;
        state.scale = Math.min(2.6, Math.max(0.4, state.scale * delta));
        applyViewport();
    }}, {{ passive: false }});

    let pointerStart = null;
    graphSvg.addEventListener('pointerdown', (event) => {{
        if (event.target.closest('.graph-node')) return;
        pointerStart = {{ x: event.clientX, y: event.clientY, translateX: state.translateX, translateY: state.translateY }};
        graphSvg.setPointerCapture(event.pointerId);
    }});
    graphSvg.addEventListener('pointermove', (event) => {{
        if (!pointerStart) return;
        state.translateX = pointerStart.translateX + (event.clientX - pointerStart.x);
        state.translateY = pointerStart.translateY + (event.clientY - pointerStart.y);
        applyViewport();
    }});
    graphSvg.addEventListener('pointerup', () => {{ pointerStart = null; }});
    graphSvg.addEventListener('pointerleave', () => {{ pointerStart = null; }});

    confidenceInput.addEventListener('input', renderGraph);
    kindSelect.addEventListener('change', renderGraph);
    fileSelect.addEventListener('change', renderGraph);

    function renderApiExplorer() {{
        const paths = openapiData.paths || {{}};
        const pathEntries = Object.entries(paths).sort(([left], [right]) => left.localeCompare(right));
        if (!pathEntries.length) {{
            apiList.innerHTML = '<p>No OpenAPI paths were exported.</p>';
            return;
        }}
        apiList.innerHTML = pathEntries.map(([path, methods]) => {{
            const operations = Object.entries(methods || {{}}).map(([method, operation]) => {{
                const summary = operation.summary || operation.operationId || '';
                return `<button class="api-operation" data-path="${{path}}" data-method="${{method}}">${{method.toUpperCase()}} ${{path}}${{summary ? ' - ' + summary : ''}}</button>`;
            }}).join('');
            return `<article class="api-path"><h3>${{path}}</h3>${{operations}}</article>`;
        }}).join('');
        apiList.querySelectorAll('.api-operation').forEach((button) => {{
            button.addEventListener('click', () => showApiDetails(button.dataset.path, button.dataset.method));
        }});
        const first = apiList.querySelector('.api-operation');
        if (first) showApiDetails(first.dataset.path, first.dataset.method);
    }}

    function showApiDetails(path, method) {{
        const operation = (((openapiData.paths || {{}})[path] || {{}})[method] || {{}});
        const parameters = Array.isArray(operation.parameters) ? operation.parameters : [];
        const response = ((operation.responses || {{}})['200'] || {{}});
        const confidence = operation['x-confidence'] || 'n/a';
        apiDetails.innerHTML = `
            <strong>${{method.toUpperCase()}} ${{path}}</strong>
            <p>${{operation.summary || operation.operationId || 'No summary available.'}}</p>
            <p>Confidence: ${{confidence}}</p>
            <p>Source: ${{operation['x-source-file'] || 'n/a'}}</p>
            <p>Evidence: ${{operation['x-evidence'] || 'n/a'}}</p>
            <p>Path parameters</p><ul>${{parameters.length ? parameters.map((parameter) => `<li>${{parameter.name}}</li>`).join('') : '<li>None</li>'}}</ul>
            <p>200 response</p><pre>${{JSON.stringify(response, null, 2)}}</pre>
        `;
    }}

    renderGraph();
    renderApiExplorer();
}})();
</script>
"""

    return "".join(
        [
            "<!doctype html>",
            '<html lang="en"><head><meta charset="utf-8">',
            f"<title>{html.escape(project_name)} report</title>",
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<style>",
            "body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f4f1ea;color:#1f2430;}",
            ".page{max-width:1200px;margin:0 auto;padding:24px;}",
            ".hero{background:linear-gradient(135deg,#f0d8a8,#d8ecff);padding:24px;border-radius:18px;margin-bottom:20px;}",
            "nav{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0 24px;}",
            "nav a{text-decoration:none;color:#0b4f6c;background:#fff;padding:8px 12px;border-radius:999px;border:1px solid #d5d9e0;}",
            "section{background:#fff;border:1px solid #e2e5ea;border-radius:18px;padding:20px;margin-bottom:20px;}",
            ".file-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;}",
            ".file-card{border:1px solid #e2e5ea;border-radius:14px;padding:16px;background:#fcfcfd;}",
            ".file-card-header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;}",
            ".file-card-header h3{margin:0;font-size:1rem;word-break:break-word;}",
            ".trust-badge{display:inline-block;padding:6px 10px;border-radius:999px;font-size:.8rem;font-weight:600;text-transform:uppercase;}",
            ".trust-high{background:#dff7e5;color:#1b6b39;}",
            ".trust-moderate{background:#fff2cf;color:#8a6116;}",
            ".trust-guarded{background:#ffe0da;color:#9e2e1f;}",
            ".entry-list{padding-left:18px;margin:0;}",
            ".entry-list li{margin:0 0 8px;}",
            ".entry-type{color:#5f6b7a;font-weight:600;}",
            ".entry-doc{display:block;color:#4d5562;margin-top:4px;}",
            ".inline-prefix{display:inline-block;margin-right:6px;font-weight:700;color:#9e2e1f;}",
            ".graph-toolbar{display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:0 0 16px;}",
            ".graph-toolbar label,.graph-toolbar select{font-size:.92rem;}",
            ".graph-toolbar input[type=range]{width:180px;vertical-align:middle;}",
            ".graph-layout,.api-layout{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:16px;}",
            ".graph-canvas{min-height:720px;overflow:hidden;border:1px solid #e2e5ea;border-radius:14px;background:linear-gradient(180deg,#fbfcfe,#f2f7ff);}",
            ".graph-canvas svg{width:100%;height:720px;display:block;cursor:grab;touch-action:none;}",
            ".graph-canvas svg:active{cursor:grabbing;}",
            ".graph-edge{stroke:#9aa7b5;stroke-opacity:.35;stroke-width:1.5;}",
            ".graph-node{cursor:pointer;}",
            ".graph-node-circle{fill:#0b4f6c;stroke:#fff;stroke-width:2;}",
            ".kind-file{fill:#1f6f8b;}",
            ".kind-class{fill:#5d7ba6;}",
            ".kind-function{fill:#4f8f66;}",
            ".kind-method{fill:#4477aa;}",
            ".kind-route{fill:#a05d2e;}",
            ".kind-schema{fill:#7762a8;}",
            ".kind-constant{fill:#9b5f74;}",
            ".kind-module{fill:#5d8c7b;}",
            ".kind-cli-command{fill:#7a6c4a;}",
            ".kind-mcp-tool{fill:#7f6a8a;}",
            ".graph-node-label{font-size:11px;fill:#203040;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round;}",
            ".graph-details,.api-details{border:1px solid #e2e5ea;border-radius:14px;background:#fcfcfd;padding:16px;overflow:auto;}",
            ".api-path{border:1px solid #e2e5ea;border-radius:12px;padding:12px;margin-bottom:12px;background:#fff;}",
            ".api-path h3{margin:0 0 8px;font-size:.98rem;word-break:break-word;}",
            ".api-operation{display:block;width:100%;text-align:left;margin:6px 0;padding:8px 10px;border:1px solid #d5d9e0;border-radius:10px;background:#f7f9fc;cursor:pointer;}",
            ".api-operation:hover{background:#edf4ff;border-color:#9fb6d9;}",
            "pre{white-space:pre-wrap;word-break:break-word;background:#f6f8fb;padding:16px;border-radius:12px;overflow:auto;}",
            "code{font-family:Consolas,monospace;}",
            "</style></head><body><div class=\"page\">",
            f'<header class="hero"><h1>Project Specification: {html.escape(project_name)}</h1>'
            + (f"<p>Generated: {html.escape(generated_at)}</p>" if generated_at else "") + "</header>",
            f"<nav>{nav_html}</nav>",
            f'<section id="folder-structure"><h2>Folder structure</h2><ul>{folder_html}</ul></section>',
            '<section id="file-structures"><h2>File structures</h2><div class="file-grid">',
            "".join(file_cards),
            "</div></section>",
            graph_section_html,
            api_explorer_html,
            _section_pre("parser-trust", "Parser trust", parser_trust_lines),
            _section_pre("relations-structure", "Relations structure", relation_lines),
            _section_pre("flow-structure", "Flow structure", flow_lines),
            _section_pre("api-endpoints", "API endpoints", api_lines),
            exposure_html,
            report_script,
            "</div></body></html>",
        ]
    )
