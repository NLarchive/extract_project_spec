"""Centralized parser trust and capability policy helpers."""
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, Optional
from scanner.benchmark_provenance import freshness, expected_sample_size

_benchmark_confidence_cache: Optional[Dict[str, float]] = None
_confidence_floor_cache: Optional[Dict[str, float]] = None
# Minimum parser confidence required when --fail-on-guarded is enabled.
FAIL_ON_GUARDED_THRESHOLD: float = 0.70


def _confidence_to_trust(confidence: float) -> str:
    """Derive a trust level label from a measured confidence score."""
    if confidence >= 0.85:
        return "high"
    if confidence >= FAIL_ON_GUARDED_THRESHOLD:
        return "moderate"
    return "low"


def load_benchmark_confidence(script_dir: str) -> Dict[str, float]:
    """Load parser confidence values derived from benchmark precision/recall."""
    global _benchmark_confidence_cache
    if _benchmark_confidence_cache is not None:
        return _benchmark_confidence_cache

    results_path = os.path.join(script_dir, "benchmarks", "results.json")
    if not os.path.isfile(results_path):
        _benchmark_confidence_cache = {}
        return _benchmark_confidence_cache

    try:
        with open(results_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, json.JSONDecodeError):
        _benchmark_confidence_cache = {}
        return _benchmark_confidence_cache

    parser_scores = payload.get("measured_parsers", payload.get("parsers")) if isinstance(payload, dict) else {}
    if not isinstance(parser_scores, dict):
        _benchmark_confidence_cache = {}
        return _benchmark_confidence_cache

    derived: Dict[str, float] = {}
    for module_name, metrics in parser_scores.items():
        if not isinstance(metrics, dict):
            continue
        sample_size = expected_sample_size(metrics)
        if not isinstance(sample_size, (int, float)) or sample_size < 10:
            continue
        precision = metrics.get("precision")
        recall = metrics.get("recall")
        if not isinstance(precision, (int, float)) or isinstance(precision, bool) or not math.isfinite(precision):
            continue
        if isinstance(recall, (int, float)) and math.isfinite(recall) and (precision + recall) > 0:
            score = (2.0 * float(precision) * float(recall)) / (float(precision) + float(recall))
        else:
            score = float(precision)
        derived[module_name] = max(0.0, min(1.0, score))

    _benchmark_confidence_cache = derived
    return _benchmark_confidence_cache


def load_confidence_floors(script_dir: str) -> Dict[str, float]:
    """Load optional parser confidence floors from benchmark expectations."""
    global _confidence_floor_cache
    if _confidence_floor_cache is not None:
        return _confidence_floor_cache

    expectations_path = os.path.join(script_dir, "benchmarks", "expectations.json")
    if not os.path.isfile(expectations_path):
        _confidence_floor_cache = {}
        return _confidence_floor_cache

    try:
        with open(expectations_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, json.JSONDecodeError):
        _confidence_floor_cache = {}
        return _confidence_floor_cache

    floors = payload.get("parser_confidence_floors") if isinstance(payload, dict) else {}
    if not isinstance(floors, dict):
        _confidence_floor_cache = {}
        return _confidence_floor_cache

    parsed: Dict[str, float] = {}
    for module_name, floor in floors.items():
        if isinstance(floor, (int, float)):
            parsed[str(module_name)] = max(0.0, min(1.0, float(floor)))

    _confidence_floor_cache = parsed
    return _confidence_floor_cache


def parser_capability_status(parser_module: Any) -> Dict[str, Any]:
    """Return normalized parser capability status for reporting and diagnostics."""
    capability_status = getattr(parser_module, "capability_status", None) if parser_module is not None else None
    if callable(capability_status):
        try:
            status = capability_status()
        except Exception:  # noqa: BLE001
            status = None
        if isinstance(status, dict):
            return status
    return {
        "warning": False,
        "code": "parser-capability-native",
        "message": "Primary parser backend is active.",
    }


def enrich_parser_metadata(
    module_name: str,
    base_meta: Dict[str, Any],
    script_dir: str,
    parser_module: Any = None,
) -> Dict[str, Any]:
    """Apply centralized confidence and capability policy to parser metadata."""
    meta = dict(base_meta)
    benchmark_confidence = load_benchmark_confidence(script_dir).get(module_name)
    if benchmark_confidence is not None:
        static_confidence = meta.get("confidence")
        if isinstance(static_confidence, (int, float)):
            blended = (0.6 * float(benchmark_confidence)) + (0.4 * float(static_confidence))
            meta["confidence"] = max(0.0, min(1.0, blended))
            meta["confidence_source"] = "benchmark-blend"
        else:
            meta["confidence"] = benchmark_confidence
            meta["confidence_source"] = "benchmark-f1"
    else:
        meta["confidence_source"] = "static"

    confidence_floor = load_confidence_floors(script_dir).get(module_name)
    if isinstance(confidence_floor, (int, float)):
        confidence = meta.get("confidence")
        if isinstance(confidence, (int, float)) and float(confidence) < float(confidence_floor):
            meta["confidence"] = float(confidence_floor)
            source = str(meta.get("confidence_source") or "static")
            meta["confidence_source"] = f"{source}+floor"
            meta["confidence_floor"] = float(confidence_floor)

    if module_name == "yaml_parser":
        try:
            import yaml as _yaml  # type: ignore  # noqa: F401
        except ImportError:
            meta["parser_mode"] = "regex-fallback"
            meta["trust_level"] = "guarded"
            meta["confidence"] = 0.52
            meta["confidence_source"] = "fallback"
            meta["summary"] = (
                "YAML parsing is running in regex fallback mode; nested structure trust is reduced until PyYAML is available."
            )

    try:
        with open(os.path.join(script_dir, "benchmarks", "results.json"), encoding="utf-8") as handle:
            evidence = json.load(handle)
        metrics = (evidence.get("measured_parsers", evidence.get("parsers")) or {}).get(module_name) or {}
        meta["benchmark_sample_size"] = expected_sample_size(metrics)
        meta["benchmark_date"] = evidence.get("generated_at")
        meta["benchmark_warnings"] = freshness(evidence, script_dir)
    except (OSError, ValueError, TypeError, AttributeError):
        meta["benchmark_sample_size"] = 0
        meta["benchmark_date"] = None
        meta["benchmark_warnings"] = ["benchmark evidence unavailable"]
    source = str(meta.get("confidence_source") or "static")
    meta["confidence_label"] = "floored" if "+floor" in source else "measured" if source.startswith("benchmark") else "fallback"

    capability = parser_capability_status(parser_module)
    meta["capability"] = capability
    confidence = meta.get("confidence")
    if isinstance(confidence, (int, float)):
        meta["trust_level"] = _confidence_to_trust(float(confidence))
    return meta
