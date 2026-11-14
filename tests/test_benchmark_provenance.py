"""Confidence evidence sampling and freshness checks."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import subprocess
import sys

from scanner import trust_policy
from scanner.benchmark_provenance import freshness, parser_hashes, corpus_hash


def _root(tmp_path):
    (tmp_path / 'parsers').mkdir()
    (tmp_path / 'parsers/custom_parser.py').write_text('x=1',encoding='utf-8')
    (tmp_path / 'benchmarks').mkdir()
    (tmp_path / 'benchmarks/repos.json').write_text('{}',encoding='utf-8')
    (tmp_path / 'benchmarks/expectations.json').write_text('{}',encoding='utf-8')
    return tmp_path


def test_freshness_detects_age_source_and_corpus_changes(tmp_path):
    root = _root(tmp_path)
    now = datetime.now(timezone.utc)
    data = {'generated_at': now.isoformat(), 'provenance': {'parser_hashes': parser_hashes(root), 'corpus_hash': corpus_hash(root)}}
    assert freshness(data, root, now=now) == []
    assert freshness(data, root, now=now + timedelta(days=31))
    (root / 'parsers/custom_parser.py').write_text('x=2',encoding='utf-8')
    assert any('source changed' in warning for warning in freshness(data, root, now=now))
    (root / 'benchmarks/repos.json').write_text('{"repos":[]}',encoding='utf-8')
    assert any('corpus changed' in warning for warning in freshness(data, root, now=now))


def test_small_samples_use_fallback_and_large_samples_are_measured(tmp_path, monkeypatch):
    root = _root(tmp_path)
    payload = {'generated_at': datetime.now(timezone.utc).isoformat(), 'parsers': {'custom': {'precision': 1, 'recall': 1, 'hits': 2, 'misses': 0}}}
    path = root / 'benchmarks/results.json'
    path.write_text(json.dumps(payload),encoding='utf-8')
    monkeypatch.setattr(trust_policy,'_benchmark_confidence_cache',None)
    monkeypatch.setattr(trust_policy,'_confidence_floor_cache',None)
    meta = trust_policy.enrich_parser_metadata('custom',{'confidence':0.6},str(root))
    assert meta['confidence_label']=='fallback' and meta['benchmark_sample_size']==2
    payload['parsers']['custom']['hits']=20
    path.write_text(json.dumps(payload),encoding='utf-8')
    monkeypatch.setattr(trust_policy,'_benchmark_confidence_cache',None)
    meta = trust_policy.enrich_parser_metadata('custom',{'confidence':0.6},str(root))
    assert meta['confidence_label']=='measured' and meta['benchmark_sample_size']==20


def test_freshness_cli_can_fail_without_cloning():
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([sys.executable,str(root/'benchmarks/run.py'),'--check-freshness','--fail-stale'],capture_output=True,text=True)
    assert result.returncode==1 and 'Warning:' in result.stdout


def test_shared_and_vendor_changes_invalidate_parser_measurements(tmp_path):
    root = _root(tmp_path)
    directory = root / 'parsers'
    (directory / 'js_parser.py').write_text('x=1',encoding='utf-8')
    (directory / 'js_ast_helper.mjs').write_text('x=1',encoding='utf-8')
    (directory / 'line_numbers.py').write_text('x=1',encoding='utf-8')
    (directory / 'vendor').mkdir()
    vendor = directory / 'vendor/babel_parser.cjs'
    vendor.write_text('x=1',encoding='utf-8')
    before=parser_hashes(root)
    vendor.write_text('x=22',encoding='utf-8')
    after=parser_hashes(root)
    assert before['js_parser'] != after['js_parser']
    assert before['custom_parser'] == after['custom_parser']
    (directory / 'line_numbers.py').write_text('x=222',encoding='utf-8')
    final=parser_hashes(root)
    assert after['custom_parser'] != final['custom_parser'] and after['js_parser'] != final['js_parser']


def test_smoke_fixture_aggregate_cannot_supply_measured_confidence(tmp_path, monkeypatch):
    root = _root(tmp_path)
    payload={'parsers': {'custom': {'precision':1,'recall':1,'hits':100,'misses':0}}, 'measured_parsers': {}}
    (root/'benchmarks/results.json').write_text(json.dumps(payload),encoding='utf-8')
    monkeypatch.setattr(trust_policy,'_benchmark_confidence_cache',None)
    assert trust_policy.load_benchmark_confidence(str(root)) == {}


def test_malformed_sample_sizes_cannot_become_measured_confidence(tmp_path, monkeypatch):
    from scanner.benchmark_provenance import expected_sample_size
    for metrics in ({'hits':None,'misses':'many'}, {'sample_size':'100'}, {'sample_size':float('nan')}, {'sample_size':-1}):
        assert expected_sample_size(metrics)==0
    assert freshness({}, tmp_path)


def test_static_confidence_floor_is_labeled_floored(monkeypatch):
    monkeypatch.setattr(trust_policy, 'load_benchmark_confidence', lambda _: {})
    monkeypatch.setattr(trust_policy, 'load_confidence_floors', lambda _: {'custom': 0.8})
    meta = trust_policy.enrich_parser_metadata('custom', {'confidence': 0.6}, '.')
    assert meta['confidence_label'] == 'floored' and meta['confidence'] == 0.8
