"""
python_parser.py
Extracts classes, methods, functions, and constants from Python files using
the built-in ast module with full signature support (type annotations, return
types). Adapted from the project's example structure extractors.

Returns list of dicts: name, type, parent, signature, docstring, line
"""

import ast
import re
from typing import List, Dict, Any, Union

_FuncNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]


def _fmt_arg(node: ast.arg) -> str:
    """Render a Python function argument with its annotation when available.

    @param node: AST argument node to format.
    @returns: Argument string with an appended type annotation when possible.
    """
    s = node.arg
    if node.annotation:
        try:
            if hasattr(ast, "unparse"):
                s += f": {ast.unparse(node.annotation)}"
            elif isinstance(node.annotation, ast.Name):
                s += f": {node.annotation.id}"
            elif isinstance(node.annotation, ast.Subscript):
                if isinstance(node.annotation.value, ast.Name):
                    container = node.annotation.value.id
                    sl = node.annotation.slice
                    actual = getattr(sl, "value", sl)
                    elem = actual.id if isinstance(actual, ast.Name) else "..."
                    s += f": {container}[{elem}]"
                else:
                    s += ": ..."
            else:
                s += ": ..."
        except Exception:
            s += ": ..."
    return s


def _signature(node: _FuncNode) -> str:
    """Build a readable Python function signature from an AST node.

    @param node: AST function node to render.
    @returns: Signature string including arguments and an inferred return annotation.
    """
    args: List[str] = []
    for a in node.args.args:
        args.append(_fmt_arg(a))
    if node.args.vararg:
        args.append(f"*{node.args.vararg.arg}")
    if node.args.kwonlyargs:
        if not node.args.vararg:
            args.append("*")
        for kw in node.args.kwonlyargs:
            args.append(_fmt_arg(kw))
    if node.args.kwarg:
        args.append(f"**{node.args.kwarg.arg}")

    ret = ""
    if node.returns:
        try:
            if hasattr(ast, "unparse"):
                ret = f" -> {ast.unparse(node.returns)}"
            elif isinstance(node.returns, ast.Name):
                ret = f" -> {node.returns.id}"
            elif isinstance(node.returns, ast.Constant) and node.returns.value is None:
                ret = " -> None"
            elif isinstance(node.returns, ast.Subscript):
                if isinstance(node.returns.value, ast.Name):
                    container = node.returns.value.id
                    sl = node.returns.slice
                    actual = getattr(sl, "value", sl)
                    elem = actual.id if isinstance(actual, ast.Name) else "..."
                    ret = f" -> {container}[{elem}]"
                else:
                    ret = " -> ..."
            else:
                ret = " -> ..."
        except Exception:
            ret = " -> ..."
    return f"def {node.name}({', '.join(args)}){ret}"


_BodyNode = Union[ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module]


def _comment_summary(lines: List[str], start_line: int) -> str:
    """Extract a compact summary from comment lines above a symbol.

    @param lines: Source file split into individual lines.
    @param start_line: 1-based line number where the target symbol starts.
    @returns: Joined comment summary text, or an empty string when none exists.
    """
    idx = start_line - 2
    skipped_blank = False
    comment_lines: List[str] = []

    while idx >= 0:
        stripped = lines[idx].strip()
        if stripped.startswith("#"):
            text = stripped.lstrip("#").strip()
            text = re.sub(r"^[=\-─\s]+|[=\-─\s]+$", "", text)
            if text:
                comment_lines.insert(0, text)
            idx -= 1
            continue
        if stripped == "" and not comment_lines and not skipped_blank:
            skipped_blank = True
            idx -= 1
            continue
        break

    return " ".join(comment_lines)[:200]


def _docstring(node: _BodyNode) -> str:
    """Extract the first paragraph of a Python docstring.

    @param node: AST module, class, or function node that may contain a docstring.
    @returns: First paragraph of the docstring, or an empty string when absent.
    """
    if (
        node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
        and isinstance(node.body[0].value.value, str)
    ):
        doc = node.body[0].value.value.strip()
        first = doc.split("\n\n")[0].replace("\n", " ").strip()
        return first[:200]
    return ""


def _callee_name_from_expr(node: ast.expr) -> str:
    """Return a readable dotted name from a call expression target.

    @param node: AST expression node representing the call target.
    @returns: Dotted name string, or empty string for unrepresentable targets.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        obj = _callee_name_from_expr(node.value)
        return f"{obj}.{node.attr}" if obj else node.attr
    return ""


class _CallVisitor(ast.NodeVisitor):
    """Collect call sites from within function and method bodies.

    Tracks the innermost enclosing function name on a stack so each
    call can be attributed to the correct containing symbol.
    """

    def __init__(self) -> None:
        """Initialize with an empty call list and function name stack."""
        self.calls: List[Dict[str, Any]] = []
        self._fn_stack: List[str] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Push function name, recurse, then pop.

        @param node: AST FunctionDef node being visited.
        """
        self._fn_stack.append(node.name)
        self.generic_visit(node)
        self._fn_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Push async function name, recurse, then pop.

        @param node: AST AsyncFunctionDef node being visited.
        """
        self._fn_stack.append(node.name)
        self.generic_visit(node)
        self._fn_stack.pop()

    def visit_Call(self, node: ast.Call) -> None:
        """Record a call site when inside a named function context.

        @param node: AST Call node being visited.
        """
        if self._fn_stack:
            callee = _callee_name_from_expr(node.func)
            if callee:
                self.calls.append({
                    "callee": callee,
                    "inside": self._fn_stack[-1],
                    "line": node.lineno,
                    "evidence": f"{callee}(...)",
                })
        self.generic_visit(node)


def _parse_impl(content: str, file_path: str) -> Dict[str, Any]:
    """Parse Python source and return both definition entries and call sites.

    @param content: UTF-8 text content of the Python source file.
    @param file_path: Absolute path used in the AST parse call for error messages.
    @returns: Dict with ``defs`` (definition entries) and ``calls`` (call sites).
    """
    try:
        tree = ast.parse(content, filename=file_path)
    except Exception:
        return {"defs": [], "calls": []}

    results: List[Dict[str, Any]] = []
    lines = content.splitlines()
    constant_block_doc = ""
    prev_was_constant = False

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            prev_was_constant = False
            constant_block_doc = ""
            results.append(
                {
                    "name": node.name,
                    "type": "function",
                    "parent": "",
                    "signature": _signature(node),
                    "docstring": _docstring(node),
                    "line": node.lineno,
                }
            )
        elif isinstance(node, ast.ClassDef):
            prev_was_constant = False
            constant_block_doc = ""
            bases: List[str] = []
            for base in node.bases:
                if isinstance(base, ast.Name):
                    bases.append(base.id)
                elif isinstance(base, ast.Attribute):
                    bases.append(base.attr)
            base_sig = f"({', '.join(bases)})" if bases else ""
            results.append(
                {
                    "name": node.name,
                    "type": "class",
                    "parent": "",
                    "signature": f"class {node.name}{base_sig}",
                    "docstring": _docstring(node),
                    "line": node.lineno,
                    "bases": bases,
                }
            )
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    results.append(
                        {
                            "name": item.name,
                            "type": "method",
                            "parent": node.name,
                            "signature": _signature(item),
                            "docstring": _docstring(item),
                            "line": item.lineno,
                        }
                    )
        elif isinstance(node, ast.Assign):
            if (
                len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id.isupper()
            ):
                doc = _comment_summary(lines, node.lineno)
                if not doc and prev_was_constant:
                    doc = constant_block_doc
                elif doc:
                    constant_block_doc = doc
                prev_was_constant = True
                results.append(
                    {
                        "name": node.targets[0].id,
                        "type": "constant",
                        "parent": "",
                        "signature": f"{node.targets[0].id} = ...",
                        "docstring": doc,
                        "line": node.lineno,
                    }
                )
            else:
                prev_was_constant = False
                constant_block_doc = ""
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id.isupper():
                doc = _comment_summary(lines, node.lineno)
                if not doc and prev_was_constant:
                    doc = constant_block_doc
                elif doc:
                    constant_block_doc = doc
                prev_was_constant = True
                results.append(
                    {
                        "name": node.target.id,
                        "type": "constant",
                        "parent": "",
                        "signature": f"{node.target.id}: ...",
                        "docstring": doc,
                        "line": node.lineno,
                    }
                )
            else:
                prev_was_constant = False
                constant_block_doc = ""
        else:
            prev_was_constant = False
            constant_block_doc = ""

    visitor = _CallVisitor()
    visitor.visit(tree)

    return {"defs": results, "calls": visitor.calls}


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse a Python file and return structured definition entries.

    @param file_path: Absolute path to the Python file to parse.
    @returns: Definition entries for top-level functions, classes, methods, and constants.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except Exception:
        return []
    return _parse_impl(content, file_path)["defs"]


def parse_report(file_path: str) -> Dict[str, Any]:
    """Parse a Python file and return definition entries plus call-site data.

    @param file_path: Absolute path to the Python file to parse.
    @returns: Dict with ``defs`` (definition list) and ``calls`` (call-site list).
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except Exception:
        return {"defs": [], "calls": []}
    return _parse_impl(content, file_path)
