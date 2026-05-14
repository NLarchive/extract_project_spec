"""Smoke tests for each built-in parser using small temporary source fixtures."""

import importlib
import tempfile
import unittest


class ParserSmokeTests(unittest.TestCase):
    """Smoke tests covering the individual parser modules on small fixtures."""

    def _write_temp_file(self, suffix: str, content: str) -> str:
        """Write a temporary file for a parser smoke test and return its path.

        @param suffix: File extension to apply to the temporary file.
        @param content: Text content to write into the temporary file.
        @returns: Absolute path to the created temporary file.
        """
        temp_dir = tempfile.gettempdir()
        path = tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=temp_dir).name
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_python_parser_parses_class_function_and_constant(self):
        """Verify the Python parser extracts functions and constants from a simple module."""
        python_parser = importlib.import_module("parsers.python_parser")
        content = """
# Shared constant settings
CONSTANT = 42

def hello(name: str) -> str:
    return f'Hello {name}'
"""
        path = self._write_temp_file(".py", content)
        try:
            results = python_parser.parse(path)
            self.assertTrue(any(r["type"] == "function" and r["name"] == "hello" for r in results))
            self.assertTrue(any(r["type"] == "constant" and r["name"] == "CONSTANT" for r in results))
            constant = next(r for r in results if r["type"] == "constant" and r["name"] == "CONSTANT")
            self.assertEqual(constant["docstring"], "Shared constant settings")
        finally:
            import os

            os.remove(path)

    def test_html_parser_parses_title_meta_and_headings(self):
        """Verify the HTML parser extracts title, meta, and heading entries."""
        html_parser = importlib.import_module("parsers.html_parser")
        content = """
<!DOCTYPE html>
<html>
<head>
  <title>Example</title>
  <meta name=description content="Sample page">
</head>
<body>
  <h1>Welcome</h1>
</body>
</html>
"""
        path = self._write_temp_file(".html", content)
        try:
            results = html_parser.parse(path)
            self.assertTrue(any(r["type"] == "title" for r in results))
            self.assertTrue(any(r["type"] == "meta" for r in results))
            self.assertTrue(any(r["type"] == "heading-1" for r in results))
        finally:
            import os

            os.remove(path)

    def test_js_parser_parses_class_and_function(self):
        """Verify the JS parser extracts a class and its documented method."""
        js_parser = importlib.import_module("parsers.js_parser")
        content = """
/** Class docs */
class Greeter {
  /** Say hello */
  sayHello(name) {
    return `Hello ${name}`;
  }
}
function greet() {}
"""
        path = self._write_temp_file(".js", content)
        try:
            results = js_parser.parse(path)
            self.assertTrue(any(r["type"] == "class" and r["name"] == "Greeter" for r in results))
            self.assertTrue(any(r["type"] == "method" and r["name"] == "sayHello" for r in results))
        finally:
            import os

            os.remove(path)

    def test_css_parser_parses_selectors_variables_and_mixins(self):
        """Verify the CSS parser extracts variables, mixins, and selectors."""
        css_parser = importlib.import_module("parsers.css_parser")
        content = """
:root {
  --main-color: #f00;
}

/* === Header === */

@mixin card($shadow) {
  box-shadow: $shadow;
}

.card {
  padding: 1rem;
}
"""
        path = self._write_temp_file(".css", content)
        try:
            results = css_parser.parse(path)
            types = {r["type"] for r in results}
            self.assertIn("css-variable", types)
            self.assertIn("mixin", types)
            self.assertIn("selector", types)
        finally:
            import os

            os.remove(path)

    def test_css_parser_deduplicates_banner_sections(self):
        """Verify repeated banner comments are collapsed to a single section entry."""
        css_parser = importlib.import_module("parsers.css_parser")
        content = """
/* === Layout === */

.layout {
  display: grid;
}

/* === Layout === */
    """
        path = self._write_temp_file(".css", content)
        try:
            results = css_parser.parse(path)
            sections = [item for item in results if item["type"] == "section"]
            self.assertEqual(len(sections), 1)
            self.assertEqual(sections[0]["name"], "Layout")
        finally:
          import os

          os.remove(path)

    def test_markdown_parser_parses_frontmatter_and_headings(self):
        """Verify the Markdown parser extracts front matter and heading entries."""
        md_parser = importlib.import_module("parsers.md_parser")
        content = "---\ntitle: Test Page\ndescription: A sample\n---\n\n# Heading One\n## Heading Two\n"
        path = self._write_temp_file(".md", content)
        try:
            results = md_parser.parse(path)
            self.assertTrue(any(r["type"] == "frontmatter" for r in results))
            self.assertTrue(any(r["type"] == "heading-1" for r in results))
            self.assertTrue(any(r["type"] == "heading-2" for r in results))
        finally:
            import os

            os.remove(path)

    def test_php_parser_parses_class_function_and_constant(self):
        """Verify the PHP parser extracts classes, functions, and constants."""
        php_parser = importlib.import_module("parsers.php_parser")
        content = """
<?php
class User {
  public function login() {}
}
const API_KEY = 'x';
"""
        path = self._write_temp_file(".php", content)
        try:
            results = php_parser.parse(path)
            self.assertTrue(any(r["type"] == "class" and r["name"] == "User" for r in results))
            self.assertTrue(any(r["type"] in {"method", "function"} and r["name"] == "login" for r in results))
            self.assertTrue(any(r["type"] == "constant" and r["name"] == "API_KEY" for r in results))
        finally:
            import os

            os.remove(path)

    def test_php_parser_keeps_docblock_with_attribute_blocks(self):
        """Verify PHP 8 attributes between a docblock and symbol do not break docstring capture."""
        php_parser = importlib.import_module("parsers.php_parser")
        content = """
<?php
/**
 * User entity.
 */
#[Entity]
readonly class User {
  /** Load a user by id. */
  #[Route('/users/{id}')]
  public function load(int $id): User {
    return $this;
  }
}
"""
        path = self._write_temp_file(".php", content)
        try:
            results = php_parser.parse(path)
            user = next(item for item in results if item["type"] == "class" and item["name"] == "User")
            load = next(item for item in results if item["type"] == "method" and item["name"] == "load")
            self.assertEqual(user["docstring"], "User entity.")
            self.assertEqual(load["docstring"], "Load a user by id.")
        finally:
            import os

            os.remove(path)

    def test_sql_parser_parses_tables_and_procedures(self):
        """Verify the SQL parser extracts tables and procedures with names intact."""
        sql_parser = importlib.import_module("parsers.sql_parser")
        content = """
-- Customer table
CREATE TABLE customers (id INT PRIMARY KEY);

-- Add customer procedure
CREATE PROCEDURE add_customer(IN name VARCHAR(100))
BEGIN
END;
"""
        path = self._write_temp_file(".sql", content)
        try:
            results = sql_parser.parse(path)
            self.assertTrue(any(r["type"] == "table" and r["name"] == "customers" for r in results))
            self.assertTrue(any(r["type"] == "procedure" and r["name"] == "add_customer" for r in results))
        finally:
            import os

            os.remove(path)

    def test_sql_parser_handles_schema_qualified_tables_and_views(self):
        """Verify schema-qualified CREATE statements are still recognized."""
        sql_parser = importlib.import_module("parsers.sql_parser")
        content = """
-- Analytics fact table
CREATE TABLE analytics.fact_events (event_id INT);

CREATE OR REPLACE VIEW recent_events AS
SELECT event_id FROM analytics.fact_events;
    """
        path = self._write_temp_file(".sql", content)
        try:
            results = sql_parser.parse(path)
            self.assertTrue(any(item["type"] == "table" and item["name"] == "fact_events" and item["parent"] == "analytics" for item in results))
            self.assertTrue(any(item["type"] == "view" and item["name"] == "recent_events" for item in results))
        finally:
            import os

            os.remove(path)

    def test_js_parser_excludes_nested_arrow_functions(self):
        """Arrow functions defined inside another function must not appear as top-level items."""
        js_parser = importlib.import_module("parsers.js_parser")
        content = """
export function renderWidget(root) {
  const closeAll = () => {};
  const onClick = (e) => {};
}
"""
        path = self._write_temp_file(".js", content)
        try:
            results = js_parser.parse(path)
            names = [r["name"] for r in results]
            self.assertIn("renderWidget", names)
            self.assertNotIn("closeAll", names)
            self.assertNotIn("onClick", names)
        finally:
            import os

            os.remove(path)

    def test_js_parser_parses_method_with_nested_paren_default(self):
        """Class methods with default params containing () must be captured correctly."""
        js_parser = importlib.import_module("parsers.js_parser")
        content = """
class Controller {
  render({ root, colorMap = new Map(), enabled = false }) {
    return root;
  }
}
"""
        path = self._write_temp_file(".js", content)
        try:
            results = js_parser.parse(path)
            self.assertTrue(any(r["type"] == "method" and r["name"] == "render" for r in results))
        finally:
            import os

            os.remove(path)

    def test_js_parser_parses_function_with_nested_paren_default(self):
        """Function signatures with call-expression defaults must not be truncated."""
        js_parser = importlib.import_module("parsers.js_parser")
        content = """
function normalizeTimeZone(value, fallback = getDetectedTimeZone()) {
  return value || fallback;
}
"""
        path = self._write_temp_file(".js", content)
        try:
            results = js_parser.parse(path)
            items = [r for r in results if r["name"] == "normalizeTimeZone"]
            self.assertEqual(len(items), 1)
            self.assertIn("getDetectedTimeZone()", items[0]["signature"])
        finally:
            import os

            os.remove(path)

    def test_js_parser_handles_optional_chaining_class_fields_and_nested_destructuring(self):
        """Modern JS/TS syntax should parse through the AST-backed helper without fallback heuristics."""
        js_parser = importlib.import_module("parsers.js_parser")
        content = """
export class WidgetController {
  label = 'ready';

  render({ user: { profile } = {}, options = getDefaults() } = {}) {
    return profile?.name ?? this.label;
  }
}

export const normalizeWidget = ({ settings: { color = pickColor() } = {} } = {}) => color;
"""
        path = self._write_temp_file(".ts", content)
        try:
            results = js_parser.parse(path)
            names = {item["name"] for item in results}
            self.assertIn("WidgetController", names)
            self.assertIn("render", names)
            self.assertIn("normalizeWidget", names)
            normalize = next(item for item in results if item["name"] == "normalizeWidget")
            self.assertIn("pickColor()", normalize["signature"])
        finally:
            import os

            os.remove(path)


if __name__ == "__main__":
    unittest.main()
