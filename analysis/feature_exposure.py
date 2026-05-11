"""Feature exposure detection for extract_project_spec.

Scans file_reports to identify:
- Data formats a project can produce/consume (JSON, CSV, ICS, NDJSON …)
- Connector/adapter patterns (BaseConnector subclasses, sync modules …)
- Data-schema hints (JSON-schema files, template definitions …)
- Cross-project bridge opportunities when two specs are compared
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from analysis.utils import read_text, to_posix

_CODE_EXTS: Set[str] = {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".php"}

_JSON_WRITE_RE = re.compile(
    r"JSON\.stringify|json\.dumps|writeFile.*\.json|saveToLocalStorage|stateToJson",
    re.IGNORECASE,
)
_CSV_WRITE_RE = re.compile(
    r"stateToCSV|csvEscape|writeFile.*\.csv|csv\.writer|to_csv|\.csv['\"]\s*\)|generateCSV",
    re.IGNORECASE,
)
_ICS_WRITE_RE = re.compile(
    r"stateToICS|BEGIN:VCALENDAR|escapeICS|\.ics['\"]\s*\)|generateICS|toICSDateTime",
    re.IGNORECASE,
)
_NDJSON_WRITE_RE = re.compile(r"\.ndjson|ndjson|appendFile.*json|changes\.ndjson", re.IGNORECASE)
_JSON_READ_RE = re.compile(
    r"JSON\.parse|json\.loads?|readFile.*\.json|loadStateFromFile|parseStateFromJson|loadFromLocalStorage",
    re.IGNORECASE,
)
_CSV_READ_RE = re.compile(
    r"parseStateFromCSV|parseCsvLine|csv\.reader|read_csv|\.csv['\"]\s*\)|parseCSV",
    re.IGNORECASE,
)
_ICS_READ_RE = re.compile(
    r"parseStateFromICS|BEGIN:VCALENDAR|unescapeICS|\.ics['\"]\s*\)|parseICS|fromICSDateTime",
    re.IGNORECASE,
)
_CONNECTOR_CLASS_RE = re.compile(r"class\s+(\w+(?:Connector|Adapter|Bridge|Sync|Client))\b")
_MAP_FUNCTION_RE = re.compile(
    r"(?:function\s+|(?:export\s+)?(?:async\s+)?function\s+|def\s+|(?:const|let|var)\s+|\b)((?:map|convert|transform|parse)\w+(?:To|From)\w+)\s*[\(=]",
)


def _is_test_file(rel_posix: str) -> bool:
    """Return True when a relative path points to a test file."""
    parts = rel_posix.lower().split("/")
    if any(part in {"tests", "test", "__tests__", "spec"} for part in parts):
        return True
    basename = parts[-1] if parts else ""
    return (
        basename.startswith("test_")
        or basename.endswith(".test.js")
        or basename.endswith(".spec.js")
    )


def detect_data_formats(root: str, file_reports: List[Tuple[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """Detect data formats a project can produce and consume."""
    produce: Dict[str, List[str]] = {"json": [], "csv": [], "ics": [], "ndjson": []}
    consume: Dict[str, List[str]] = {"json": [], "csv": [], "ics": []}

    for rel_path, _report in file_reports:
        abs_path = os.path.join(root, rel_path)
        ext = Path(abs_path).suffix.lower()
        if ext not in _CODE_EXTS:
            continue
        rp = to_posix(rel_path)
        if _is_test_file(rp):
            continue
        content = read_text(abs_path)
        if not content:
            continue

        if _JSON_WRITE_RE.search(content):
            produce["json"].append(rp)
        if _CSV_WRITE_RE.search(content):
            produce["csv"].append(rp)
        if _ICS_WRITE_RE.search(content):
            produce["ics"].append(rp)
        if _NDJSON_WRITE_RE.search(content):
            produce["ndjson"].append(rp)

        if _JSON_READ_RE.search(content):
            consume["json"].append(rp)
        if _CSV_READ_RE.search(content):
            consume["csv"].append(rp)
        if _ICS_READ_RE.search(content):
            consume["ics"].append(rp)

    for rel_path, _report in file_reports:
        rp = to_posix(rel_path)
        ext = Path(rp).suffix.lower()
        if _is_test_file(rp):
            continue
        if ext == ".json" and "schema" not in rp.lower() and rp not in produce["json"]:
            produce["json"].append(rp)
        if ext == ".csv" and rp not in produce["csv"]:
            produce["csv"].append(rp)
        if ext == ".ndjson" and rp not in produce["ndjson"]:
            produce["ndjson"].append(rp)

    return {
        "produce": {key: value for key, value in produce.items() if value},
        "consume": {key: value for key, value in consume.items() if value},
    }


def detect_schemas(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[Dict[str, str]]:
    """Find JSON-schema, OpenAPI, and data template files."""
    results: List[Dict[str, str]] = []
    for rel_path, _report in file_reports:
        rp = to_posix(rel_path)
        lower = rp.lower()
        ext = Path(rp).suffix.lower()
        if "schema" in lower and ext in {".json", ".yaml", ".yml"}:
            results.append({"file": rp, "kind": "schema"})
        elif "template" in lower and ext in {".json", ".csv"}:
            results.append({"file": rp, "kind": "data-template"})
        elif ("openapi" in lower or "swagger" in lower) and ext in {".json", ".yaml", ".yml"}:
            results.append({"file": rp, "kind": "openapi"})
        elif ext == ".json" and ("state" in lower or "empty" in lower or "sample" in lower):
            results.append({"file": rp, "kind": "data-template"})
    return results


def detect_connectors(root: str, file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[Dict[str, str]]:
    """Find connector classes and mapping functions in project code."""
    results: List[Dict[str, str]] = []
    seen: Set[Tuple[str, str, str]] = set()
    for rel_path, _report in file_reports:
        abs_path = os.path.join(root, rel_path)
        ext = Path(abs_path).suffix.lower()
        if ext not in _CODE_EXTS:
            continue
        rp = to_posix(rel_path)
        if _is_test_file(rp):
            continue
        content = read_text(abs_path)
        if not content:
            continue
        for match in _CONNECTOR_CLASS_RE.finditer(content):
            key = (rp, "connector", match.group(1))
            if key not in seen:
                seen.add(key)
                results.append({"file": rp, "kind": "connector", "name": match.group(1)})
        for match in _MAP_FUNCTION_RE.finditer(content):
            key = (rp, "mapping", match.group(1))
            if key not in seen:
                seen.add(key)
                results.append({"file": rp, "kind": "mapping", "name": match.group(1)})
    return results


def detect_http_apis(file_reports: List[Tuple[str, Dict[str, Any]]]) -> List[Dict[str, str]]:
    """Collect all HTTP route APIs already detected by the main extractor."""
    results: List[Dict[str, str]] = []
    for rel_path, report in file_reports:
        for api in report.get("apis") or []:
            results.append({
                "file": to_posix(rel_path),
                "method": api.get("method", "GET"),
                "path": api.get("path", ""),
            })
    return results


def build_exposure(
    root: str,
    file_reports: List[Tuple[str, Dict[str, Any]]],
    project_name: str = "",
) -> Dict[str, Any]:
    """Build a complete feature-exposure report for a single project."""
    if not project_name:
        project_name = os.path.basename(root)
    return {
        "project": project_name,
        "root": to_posix(root),
        "formats": detect_data_formats(root, file_reports),
        "schemas": detect_schemas(file_reports),
        "connectors": detect_connectors(root, file_reports),
        "http_apis": detect_http_apis(file_reports),
    }


def analyze_bridge(exposure_a: Dict[str, Any], exposure_b: Dict[str, Any]) -> Dict[str, Any]:
    """Compare two exposure reports and identify bridge opportunities."""
    name_a = exposure_a.get("project", "A")
    name_b = exposure_b.get("project", "B")

    a_produce = set(exposure_a.get("formats", {}).get("produce", {}).keys())
    a_consume = set(exposure_a.get("formats", {}).get("consume", {}).keys())
    b_produce = set(exposure_b.get("formats", {}).get("produce", {}).keys())
    b_consume = set(exposure_b.get("formats", {}).get("consume", {}).keys())
    all_formats = a_produce | a_consume | b_produce | b_consume

    shared_formats: Dict[str, Dict[str, bool]] = {}
    bridge_ready: List[Dict[str, str]] = []
    bridge_missing: List[Dict[str, str]] = []

    for fmt in sorted(all_formats):
        shared_formats[fmt] = {
            f"{name_a}_produce": fmt in a_produce,
            f"{name_a}_consume": fmt in a_consume,
            f"{name_b}_produce": fmt in b_produce,
            f"{name_b}_consume": fmt in b_consume,
        }
        a_to_b = fmt in a_produce and fmt in b_consume
        b_to_a = fmt in b_produce and fmt in a_consume
        if a_to_b and b_to_a:
            bridge_ready.append({"format": fmt, "direction": "bidirectional", "note": f"{name_a} ↔ {name_b} via {fmt}"})
        elif a_to_b:
            bridge_ready.append({"format": fmt, "direction": f"{name_a} → {name_b}", "note": f"{name_a} produces {fmt}, {name_b} consumes it"})
        elif b_to_a:
            bridge_ready.append({"format": fmt, "direction": f"{name_b} → {name_a}", "note": f"{name_b} produces {fmt}, {name_a} consumes it"})
        else:
            sides: List[str] = []
            if fmt in a_produce:
                sides.append(f"{name_a} produces")
            if fmt in a_consume:
                sides.append(f"{name_a} consumes")
            if fmt in b_produce:
                sides.append(f"{name_b} produces")
            if fmt in b_consume:
                sides.append(f"{name_b} consumes")
            bridge_missing.append({
                "format": fmt,
                "status": "; ".join(sides),
                "note": f"need adapter so the other project can {'consume' if fmt in a_produce or fmt in b_produce else 'produce'} {fmt}",
            })

    a_connectors = exposure_a.get("connectors", [])
    b_connectors = exposure_b.get("connectors", [])
    existing_mappings = [connector for connector in a_connectors + b_connectors if connector["kind"] == "mapping"]

    def _name_tokens(name: str) -> Set[str]:
        parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower()
        tokens = set(re.split(r"[-_\s]+", parts))
        tokens.discard("web")
        tokens.discard("connector")
        tokens.discard("adapter")
        tokens.discard("")
        return tokens

    def _connector_targets(connectors: List[Dict[str, str]], target_name: str) -> bool:
        target_tokens = _name_tokens(target_name)
        if len(target_tokens) < 2:
            flat = target_name.replace("-", "").replace("_", "").lower()
            return any(
                flat in connector.get("name", "").lower().replace("-", "").replace("_", "")
                for connector in connectors
                if connector.get("kind") == "connector"
            )
        for connector in connectors:
            if connector.get("kind") != "connector":
                continue
            overlap = target_tokens & _name_tokens(connector.get("name", ""))
            if len(overlap) >= 2:
                return True
        return False

    needed_mappings: List[Dict[str, str]] = []
    if not _connector_targets(a_connectors, name_b):
        needed_mappings.append({"from": name_a, "to": name_b, "note": f"{name_a} has no connector targeting {name_b}"})
    if not _connector_targets(b_connectors, name_a):
        needed_mappings.append({"from": name_b, "to": name_a, "note": f"{name_b} has no connector targeting {name_a}"})

    return {
        "projects": [name_a, name_b],
        "shared_formats": shared_formats,
        "bridge_ready": bridge_ready,
        "bridge_missing": bridge_missing,
        "existing_mappings": existing_mappings,
        "needed_mappings": needed_mappings,
    }


def format_exposure_section(exposure: Dict[str, Any]) -> List[str]:
    """Format a single project's exposure as tagged lines for PROJECT_SPEC.md."""
    lines: List[str] = ["## Feature exposure", ""]
    name = exposure.get("project", "unknown")
    formats = exposure.get("formats", {})
    produce = formats.get("produce", {})
    consume = formats.get("consume", {})
    if produce or consume:
        lines.append(f"data formats ({name}):")
        for fmt, files in sorted(produce.items()):
            sample = files[0] if files else ""
            extra = f" (+{len(files) - 1} more)" if len(files) > 1 else ""
            lines.append(f"    [format-produce] {fmt}: {sample}{extra}")
        for fmt, files in sorted(consume.items()):
            sample = files[0] if files else ""
            extra = f" (+{len(files) - 1} more)" if len(files) > 1 else ""
            lines.append(f"    [format-consume] {fmt}: {sample}{extra}")
        lines.append("")

    schemas = exposure.get("schemas", [])
    if schemas:
        lines.append("schemas and templates:")
        for schema in schemas:
            lines.append(f"    [{schema['kind']}] {schema['file']}")
        lines.append("")

    connectors = exposure.get("connectors", [])
    if connectors:
        lines.append("connectors and mappings:")
        for connector in connectors:
            label = connector.get("name", connector.get("file", ""))
            lines.append(f"    [{connector['kind']}] {connector['file']}: {label}")
        lines.append("")

    http_apis = exposure.get("http_apis", [])
    if http_apis:
        lines.append("http endpoints:")
        for api in http_apis:
            lines.append(f"    [route] {api['method']} {api['path']} ({api['file']})")
        lines.append("")

    return lines


def format_bridge_section(bridge: Dict[str, Any]) -> List[str]:
    """Format a bridge analysis as tagged lines."""
    projects = bridge.get("projects", ["A", "B"])
    lines: List[str] = [f"## Bridge analysis: {projects[0]} ↔ {projects[1]}", ""]

    bridge_ready = bridge.get("bridge_ready", [])
    if bridge_ready:
        lines.append("compatible format bridges:")
        for item in bridge_ready:
            lines.append(f"    [bridge-ready] {item['format']}: {item['note']}")
        lines.append("")

    bridge_missing = bridge.get("bridge_missing", [])
    if bridge_missing:
        lines.append("format gaps:")
        for item in bridge_missing:
            lines.append(f"    [bridge-missing] {item['format']}: {item['status']}")
        lines.append("")

    existing = bridge.get("existing_mappings", [])
    if existing:
        lines.append("existing mapping functions:")
        for item in existing:
            lines.append(f"    [mapping-exists] {item['file']}: {item['name']}")
        lines.append("")

    needed = bridge.get("needed_mappings", [])
    if needed:
        lines.append("needed mappings:")
        for item in needed:
            lines.append(f"    [mapping-needed] {item['from']} → {item['to']}: {item['note']}")
        lines.append("")

    return lines
