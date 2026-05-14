/**
 * AST helper for parsers/js_parser.py.
 *
 * Parses JS/TS source with Babel, extracts definition records, and emits
 * lightweight call-site entries used by parse_report() in Python.
 */
import fs from "node:fs";
import { parse as babelParse } from "@babel/parser";

const filePath = process.argv[2];

if (!filePath) {
  console.log(JSON.stringify({ error: "Missing file path argument" }));
  process.exit(1);
}

const content = fs.readFileSync(filePath, "utf8");

/** Normalize whitespace and coerce nullish values to an empty string. */
function clean(value) {
  return String(value || "").replace(/\s+/g, " ").trim();
}

/** Return the raw source substring covered by an AST node. */
function slice(node) {
  if (!node || typeof node.start !== "number" || typeof node.end !== "number") {
    return "";
  }
  return content.slice(node.start, node.end);
}

/** Return the 1-based source line for a node, or 0 when unavailable. */
function lineFor(node) {
  return node?.loc?.start?.line || 0;
}

/** Resolve a readable symbol name from identifier-like Babel nodes. */
function nameFor(node) {
  if (!node) {
    return "";
  }
  if (node.type === "Identifier") {
    return node.name;
  }
  if (node.type === "PrivateName") {
    return `#${nameFor(node.id)}`;
  }
  if (node.type === "StringLiteral" || node.type === "NumericLiteral") {
    return String(node.value);
  }
  return clean(slice(node));
}

/** Render parameter nodes as a compact comma-separated signature fragment. */
function paramsText(params) {
  return params.map((param) => clean(slice(param))).join(", ");
}

/** Render a compact return-type annotation for TS/Flow function nodes. */
function returnTypeText(node) {
  const raw = clean(slice(node?.returnType));
  return raw || "";
}

/** Extract a short summary from the nearest preceding JSDoc block. */
function docSummary(comments) {
  if (!Array.isArray(comments)) {
    return "";
  }
  for (let index = comments.length - 1; index >= 0; index -= 1) {
    const comment = comments[index];
    if (comment?.type !== "CommentBlock") {
      continue;
    }
    const raw = String(comment.value || "").trim();
    if (!raw.startsWith("*")) {
      continue;
    }
    const lines = [];
    for (const rawLine of raw.split(/\r?\n/)) {
      const line = rawLine.trim().replace(/^\*/, "").trim();
      if (!line) {
        if (lines.length) {
          break;
        }
        continue;
      }
      if (line.startsWith("@")) {
        break;
      }
      lines.push(line);
    }
    if (lines.length) {
      return clean(lines.join(" "));
    }
  }
  return "";
}

/** Convert a callee AST expression into a dotted call label. */
function calleeLabel(callee) {
  if (!callee) {
    return "";
  }
  if (callee.type === "Identifier") {
    return callee.name;
  }
  if (callee.type === "MemberExpression") {
    const object = calleeLabel(callee.object);
    const property = callee.computed ? clean(slice(callee.property)) : calleeLabel(callee.property);
    return [object, property].filter(Boolean).join(".");
  }
  return "";
}

/** Return the first string-like argument value from a call expression. */
function firstStringArg(args) {
  if (!Array.isArray(args) || !args.length) {
    return "";
  }
  const first = args[0];
  if (!first) {
    return "";
  }
  if (first.type === "StringLiteral") {
    return String(first.value);
  }
  if (first.type === "TemplateLiteral" && first.expressions.length === 0) {
    return first.quasis.map((item) => item.value.cooked || "").join("");
  }
  return "";
}

/** Return true when the node represents a function-like construct. */
function isFunctionLike(node) {
  return Boolean(
    node &&
      [
        "FunctionExpression",
        "ArrowFunctionExpression",
        "ObjectMethod",
        "ClassMethod",
        "ClassPrivateMethod",
      ].includes(node.type)
  );
}

/** Build a function signature string for declarations/expressions. */
function functionSignature(node, name) {
  const prefix = [];
  if (node.async) {
    prefix.push("async");
  }
  prefix.push(`function${node.generator ? "*" : ""}`);
  let signature = `${prefix.join(" ")} ${name}(${paramsText(node.params || [])})`;
  const ret = returnTypeText(node);
  if (ret) {
    signature += ` ${ret}`;
  }
  return clean(signature);
}

/** Build a signature string for arrow function expressions. */
function arrowSignature(name, node) {
  const prefix = node.async ? "async " : "";
  return clean(`${name} = ${prefix}(${paramsText(node.params || [])}) =>`);
}

/** Build a method signature string for class members. */
function methodSignature(node, name) {
  const mods = [];
  if (node.static) {
    mods.push("static");
  }
  if (node.kind === "get" || node.kind === "set") {
    mods.push(node.kind);
  }
  if (node.async) {
    mods.push("async");
  }
  const star = node.generator ? "*" : "";
  let signature = `${mods.join(" ")} ${star}${name}(${paramsText(node.params || [])})`;
  const ret = returnTypeText(node);
  if (ret) {
    signature += ` ${ret}`;
  }
  return clean(signature);
}

/** Build a signature string for class declarations. */
function classSignature(node, name) {
  const raw = clean(content.slice(node.start, node.body.start));
  return raw || `class ${name}`;
}

let ast;
try {
  ast = babelParse(content, {
    sourceType: "unambiguous",
    errorRecovery: true,
    attachComment: true,
    plugins: [
      "jsx",
      "typescript",
      "classProperties",
      "classPrivateProperties",
      "classPrivateMethods",
      "decorators-legacy",
      "objectRestSpread",
      "optionalChaining",
      "nullishCoalescingOperator",
      "dynamicImport",
      "topLevelAwait",
    ],
  });
} catch (error) {
  console.log(JSON.stringify({ error: error instanceof Error ? error.message : String(error) }));
  process.exit(1);
}

const results = [];
const seen = new Set();

/** Add one definition entry if it has not already been emitted. */
function add(entry) {
  const key = `${entry.line}:${entry.type}:${entry.parent}:${entry.name}`;
  if (seen.has(key)) {
    return;
  }
  seen.add(key);
  results.push(entry);
}

// ── Call graph collection ────────────────────────────────────────────────────

const callResults = [];
const seenCalls = new Set();

/** Add one call-site entry if it has not already been emitted. */
function addCall(entry) {
  const key = `${entry.line}:${entry.name}:${entry.parent}`;
  if (!seenCalls.has(key)) {
    seenCalls.add(key);
    callResults.push(entry);
  }
}

/** Callee roots to ignore because they are framework/test boilerplate. */
const _SKIP_CALLEES = new Set([
  "describe", "it", "test", "xit", "xtest", "suite",
  "beforeEach", "afterEach", "beforeAll", "afterAll",
  "expect", "require", "console",
]);

/** Function-like Babel node types that define local call-graph scope. */
const _FUNC_NODE_TYPES = new Set([
  "FunctionDeclaration",
  "FunctionExpression",
  "ArrowFunctionExpression",
  "ClassMethod",
  "ClassPrivateMethod",
  "ObjectMethod",
]);

/** Recursively walk an AST node and collect call sites under a function scope. */
function walkCalls(node, fnName, depth) {
  if (!node || typeof node !== "object" || depth > 40) return;

  if (node.type === "CallExpression" && fnName) {
    const callee = calleeLabel(node.callee);
    const root = callee.split(".")[0];
    if (callee && !_SKIP_CALLEES.has(root)) {
      addCall({
        name: callee,
        type: "call",
        parent: fnName,
        signature: `${callee}(...)`,
        docstring: "",
        line: lineFor(node),
        callee: callee,
        inside: fnName,
        evidence: `${callee}(...)`,
      });
    }
  }

  for (const key of Object.keys(node)) {
    if (key === "leadingComments" || key === "trailingComments" ||
        key === "loc" || key === "start" || key === "end" || key === "errors") {
      continue;
    }
    const child = node[key];
    if (child === null || child === undefined || typeof child !== "object") continue;

    if (Array.isArray(child)) {
      for (const item of child) {
        if (item && typeof item === "object" && item.type) {
          if (_FUNC_NODE_TYPES.has(item.type)) {
            const childName =
              item.id ? nameFor(item.id) :
              item.key ? nameFor(item.key) :
              fnName || "anonymous";
            walkCalls(item.body || item, childName, depth + 1);
          } else {
            walkCalls(item, fnName, depth + 1);
          }
        }
      }
    } else if (child.type) {
      if (_FUNC_NODE_TYPES.has(child.type)) {
        const childName =
          child.id ? nameFor(child.id) :
          child.key ? nameFor(child.key) :
          fnName || "anonymous";
        walkCalls(child.body || child, childName, depth + 1);
      } else {
        walkCalls(child, fnName, depth + 1);
      }
    }
  }
}

/** Extract class and method entries from a class declaration node. */
function processClass(node, comments) {
  const className = nameFor(node.id) || "AnonymousClass";
  add({
    name: className,
    type: "class",
    parent: "",
    signature: classSignature(node, className),
    docstring: docSummary(node.leadingComments || comments),
    line: lineFor(node),
  });

  for (const member of node.body?.body || []) {
    const memberName = nameFor(member.key || member.id);
    if (!memberName) {
      continue;
    }
    if (["ClassMethod", "ClassPrivateMethod", "TSDeclareMethod"].includes(member.type)) {
      add({
        name: memberName,
        type: "method",
        parent: className,
        signature: methodSignature(member, memberName),
        docstring: docSummary(member.leadingComments),
        line: lineFor(member),
      });
      continue;
    }
    if (["ClassProperty", "ClassPrivateProperty", "PropertyDefinition"].includes(member.type) && isFunctionLike(member.value)) {
      add({
        name: memberName,
        type: "method",
        parent: className,
        signature: arrowSignature(memberName, member.value),
        docstring: docSummary(member.leadingComments),
        line: lineFor(member),
      });
    }
  }
}

/** Extract function/constant entries from one variable declaration. */
function processVariableDeclaration(node, comments) {
  for (const decl of node.declarations || []) {
    const name = nameFor(decl.id);
    if (!name) {
      continue;
    }
    const init = decl.init;
    if (!init) {
      continue;
    }
    if (init.type === "FunctionExpression") {
      add({
        name,
        type: "function",
        parent: "",
        signature: functionSignature(init, name),
        docstring: docSummary(decl.leadingComments || comments),
        line: lineFor(decl),
      });
      continue;
    }
    if (init.type === "ArrowFunctionExpression") {
      add({
        name,
        type: "function",
        parent: "",
        signature: arrowSignature(name, init),
        docstring: docSummary(decl.leadingComments || comments),
        line: lineFor(decl),
      });
      continue;
    }
    if (/^[A-Z_$][A-Za-z\d_$]*$/.test(name)) {
      const keyword = clean(content.slice(node.start, node.start + 5)).startsWith("export") ? "const" : node.kind || "const";
      add({
        name,
        type: "constant",
        parent: "",
        signature: `${keyword} ${name}`,
        docstring: docSummary(decl.leadingComments || comments),
        line: lineFor(decl),
      });
    }
  }
}

/** Process one statement node and dispatch to the appropriate extractor. */
function processStatement(node, inheritedComments = []) {
  if (!node) {
    return;
  }

  if (node.type === "ExportNamedDeclaration" || node.type === "ExportDefaultDeclaration") {
    processStatement(node.declaration, node.leadingComments || inheritedComments);
    return;
  }

  if (node.type === "ClassDeclaration") {
    processClass(node, inheritedComments);
    return;
  }

  if (node.type === "FunctionDeclaration") {
    const name = nameFor(node.id) || "anonymous";
    add({
      name,
      type: "function",
      parent: "",
      signature: functionSignature(node, name),
      docstring: docSummary(node.leadingComments || inheritedComments),
      line: lineFor(node),
    });
    return;
  }

  if (node.type === "VariableDeclaration") {
    processVariableDeclaration(node, inheritedComments);
    return;
  }

  if (node.type === "ExpressionStatement") {
    processExpression(node.expression, node.leadingComments || inheritedComments, lineFor(node));
    return;
  }

  if (node.type === "BlockStatement") {
    for (const item of node.body || []) {
      processStatement(item, inheritedComments);
    }
    return;
  }

  if (node.type === "IfStatement") {
    processStatement(node.consequent, inheritedComments);
    processStatement(node.alternate, inheritedComments);
    return;
  }

  if (node.type === "TryStatement") {
    processStatement(node.block, inheritedComments);
    if (node.handler?.body) {
      processStatement(node.handler.body, inheritedComments);
    }
    processStatement(node.finalizer, inheritedComments);
  }
}

/** Process an expression node and extract test/describe blocks when present. */
function processExpression(node, comments, fallbackLine) {
  if (!node) {
    return;
  }
  if (node.type === "CallExpression") {
    const label = calleeLabel(node.callee);
    const title = firstStringArg(node.arguments);
    if (["describe", "suite", "test.describe"].includes(label) && title) {
      add({
        name: title,
        type: "describe",
        parent: "",
        signature: `${label}(\"${title}\")`,
        docstring: docSummary(comments),
        line: lineFor(node) || fallbackLine,
      });
    } else if (["it", "test", "xit", "xtest"].includes(label) && title) {
      add({
        name: title,
        type: "test",
        parent: "",
        signature: `${label}(\"${title}\")`,
        docstring: "",
        line: lineFor(node) || fallbackLine,
      });
    }

    for (const arg of node.arguments || []) {
      if (arg?.type === "ArrowFunctionExpression" || arg?.type === "FunctionExpression") {
        processStatement(arg.body, comments);
      }
    }
  }
}

for (const node of ast.program.body || []) {
  processStatement(node, node.leadingComments || []);
}

// ── Collect call graph from function bodies ──────────────────────────────────
for (const node of ast.program.body || []) {
  if (_FUNC_NODE_TYPES.has(node.type)) {
    const fnName = node.id ? nameFor(node.id) : "anonymous";
    walkCalls(node.body || node, fnName, 0);
  } else if (
    node.type === "ExportNamedDeclaration" ||
    node.type === "ExportDefaultDeclaration"
  ) {
    const decl = node.declaration;
    if (decl && _FUNC_NODE_TYPES.has(decl.type)) {
      const fnName = decl.id ? nameFor(decl.id) : "anonymous";
      walkCalls(decl.body || decl, fnName, 0);
    } else if (decl && decl.type === "ClassDeclaration") {
      walkCalls(decl, null, 0);
    }
  } else if (node.type === "ClassDeclaration") {
    walkCalls(node, null, 0);
  }
}

results.sort((left, right) => left.line - right.line || left.name.localeCompare(right.name));
console.log(JSON.stringify({ defs: results, calls: callResults }));
