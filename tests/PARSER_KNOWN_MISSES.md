# Known parser misses

These issue IDs are referenced by strict expected-failure tests in
`test_parser_edge_cases.py`. An unexpected pass requires removing or narrowing
the corresponding expected failure, so recall improvements cannot go unnoticed.
The parent task is **Add smoke and edge-case tests for untested and regex-based parsers**.

| ID | Verified limitation | Expected result |
| --- | --- | --- |
| PARSER-JAVA-001 | Generic method type parameters and qualified generic return types are not matched. | Emit `convert` from `public <T> java.util.List<T> convert(T value)`. |
| PARSER-JAVA-002 | Nested Java classes lose their enclosing type. | Emit `Inner` with parent `Outer`. |
| PARSER-KOTLIN-001 | Generic receiver/extension functions are not matched. | Emit `firstOrNull` from `fun <T> List<T>.firstOrNull()`. |
| PARSER-KOTLIN-002 | Anonymous companion objects are not emitted. | Emit a `Companion` class/object entry. |
| PARSER-KOTLIN-003 | Nested Kotlin classes lose their enclosing type. | Emit `Inner` with parent `Outer`. |

Resolved by regression coverage: PARSER-TS-001, PARSER-TS-002, and PARSER-TS-003. Their tests now pass without expected-failure markers.
