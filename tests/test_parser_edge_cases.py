"""Edge-case coverage and explicit, strict known parser misses."""
import json

import pytest
from parsers import csv_parser, json_parser, yaml_parser, java_parser, kotlin_parser, js_parser


def parse_text(tmp_path, module, extension, text):
    path = tmp_path / ("sample" + extension)
    path.write_text(text, encoding="utf-8")
    return module.parse(str(path))


@pytest.mark.parametrize("delimiter", [",", ";", "|", "\t"])
def test_csv_delimiters_and_ragged_rows(tmp_path, delimiter):
    text = delimiter.join(["first", "second", "third"]) + "\nonly-one\n" + delimiter.join(["1", "2"]) + "\n"
    items = parse_text(tmp_path, csv_parser, ".csv", text)
    assert [x["name"] for x in items] == ["first", "second", "third"]


def test_csv_leading_blanks_comments_quotes_and_column_cap(tmp_path):
    items = parse_text(tmp_path, csv_parser, ".csv", '\n# first\n# second\n"last, first",age\n"Doe, Jane",30\n')
    assert [(x["name"], x["line"]) for x in items] == [("second", 3), ("last, first", 4), ("age", 4)]
    columns = parse_text(tmp_path, csv_parser, ".csv", ",".join(f"c{i}" for i in range(250)))
    assert len(columns) == 200 and columns[-1]["name"] == "c199"


def test_json_root_arrays_nested_objects_and_invalid_input(tmp_path):
    items = parse_text(tmp_path, json_parser, ".json", json.dumps([{"x": 1}] * 30))
    assert items[0]["type"] == "json-array" and items[0]["signature"] == "[30 items]"
    value = "end"
    for _ in range(150):
        value = {"nested": value}
    items = parse_text(tmp_path, json_parser, ".json", json.dumps({"root": value}))
    assert items[0]["name"] == "root" and items[0]["signature"] == "root: {nested}"
    assert parse_text(tmp_path, json_parser, ".json", '{"broken":') == []


def test_yaml_workflow_collections_and_boolean_keys(tmp_path):
    text = "on: [push, pull_request]\njobs:\n  build:\n    name: Build\n    steps:\n      - run: echo hi\nactive: true\n"
    items = parse_text(tmp_path, yaml_parser, ".yaml", text)
    assert any(x["type"] == "yaml-on" and "push, pull_request" in x["signature"] for x in items)
    assert any(x["type"] == "yaml-job" and x["name"] == "build" and "1 steps" in x["signature"] for x in items)
    assert any(x["name"] == "active" and x["signature"] == "active: True" for x in items)


def test_java_annotations_multiline_parameters_and_nested_types(tmp_path):
    source = """public class Outer<T> {
  @Deprecated
  public String render(
      String value,
      int count
  ) { return value; }
  public static class Inner {}
}
"""
    items = parse_text(tmp_path, java_parser, ".java", source)
    assert {"Outer", "Inner", "render"} <= {x["name"] for x in items}
    assert all(x["end_line"] is None for x in items)


@pytest.mark.xfail(strict=True, reason="PARSER-JAVA-001: generic method type parameters/return types; tests/PARSER_KNOWN_MISSES.md")
def test_java_generic_method(tmp_path):
    items = parse_text(tmp_path, java_parser, ".java", "public class C {\n public <T> java.util.List<T> convert(T value) { return null; }\n}\n")
    assert any(x["name"] == "convert" for x in items)


@pytest.mark.xfail(strict=True, reason="PARSER-JAVA-002: nested type ownership; tests/PARSER_KNOWN_MISSES.md")
def test_java_inner_class_ownership(tmp_path):
    items = parse_text(tmp_path, java_parser, ".java", "public class Outer {\n public class Inner {}\n}\n")
    assert any(x["name"] == "Inner" and x["parent"] == "Outer" for x in items)


def test_kotlin_annotations_multiline_signatures_and_inner_class(tmp_path):
    source = """class Outer<T> {
 @Deprecated("old")
 fun render(
     value: String,
     count: Int
 ): String = value
 inner class Inner
 companion object { const val LIMIT = 3 }
}
"""
    items = parse_text(tmp_path, kotlin_parser, ".kt", source)
    assert {"Outer", "Inner", "render"} <= {x["name"] for x in items}


@pytest.mark.xfail(strict=True, reason="PARSER-KOTLIN-001: receiver and generic functions; tests/PARSER_KNOWN_MISSES.md")
def test_kotlin_generic_extension_function(tmp_path):
    items = parse_text(tmp_path, kotlin_parser, ".kt", "fun <T> List<T>.firstOrNull(): T? = null\n")
    assert any(x["name"] == "firstOrNull" for x in items)


@pytest.mark.xfail(strict=True, reason="PARSER-KOTLIN-002: companion object; tests/PARSER_KNOWN_MISSES.md")
def test_kotlin_companion_object(tmp_path):
    items = parse_text(tmp_path, kotlin_parser, ".kt", "class Service {\n companion object {\n  const val LIMIT = 3\n }\n}\n")
    assert any(x["type"] == "class" and x["name"] == "Companion" for x in items)


def test_typescript_generics_decorated_abstract_class_and_method(tmp_path):
    source = """@sealed
export abstract class Service<T> {
 abstract load(value: T): Promise<T>;
}
export function identity<T>(value: T): T { return value; }
"""
    items = parse_text(tmp_path, js_parser, ".ts", source)
    assert {"Service", "load", "identity"} <= {x["name"] for x in items}
    service = next(x for x in items if x["name"] == "Service")
    assert service["start_line"] == 1 and service["end_line"] == 4


def test_typescript_overload_declarations(tmp_path):
    source = "export function convert(value: string): string;\nexport function convert(value: number): number;\nexport function convert(value: unknown): unknown { return value; }\n"
    items = parse_text(tmp_path, js_parser, ".ts", source)
    assert len([x for x in items if x["name"] == "convert"]) == 3


def test_typescript_enum_exports(tmp_path):
    items = parse_text(tmp_path, js_parser, ".ts", "export enum State { Ready, Done }\n")
    assert any(x["name"] == "State" for x in items)


def test_typescript_type_only_exports(tmp_path):
    items = parse_text(tmp_path, js_parser, ".ts", "export type Identifier = string;\nexport interface User { id: Identifier; }\n")
    assert {"Identifier", "User"} <= {x["name"] for x in items}


@pytest.mark.xfail(strict=True, reason="PARSER-KOTLIN-003: nested type ownership; tests/PARSER_KNOWN_MISSES.md")
def test_kotlin_inner_class_ownership(tmp_path):
    items = parse_text(tmp_path, kotlin_parser, ".kt", "class Outer {\n inner class Inner\n}\n")
    assert any(x["name"] == "Inner" and x["parent"] == "Outer" for x in items)
