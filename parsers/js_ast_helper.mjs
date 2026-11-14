/**
 * AST helper for parsers/js_parser.py.
 *
 * Parses JS/TS source with Babel, extracts definition records, and emits
 * lightweight call-site entries used by parse_report() in Python.
 */
import fs from "node:fs";
import babel from "./vendor/babel_parser.cjs";

const { parse: babelParse } = babel;

// Keep extraction state local to each file so batch mode cannot leak symbols.
function parseSource(filePath) {
const content = fs.readFileSync(filePath, "utf8");
const sourceLines = content.split(/\r\n|\n|\r/);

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

/** Return whether a callee is an identifier or a plain dotted property. */
function isStaticCallee(callee) {
  if (callee?.type === "Identifier") return true;
  return callee?.type === "MemberExpression" && !callee.computed && isStaticCallee(callee.object);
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
  throw error;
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
  const key = `${entry.line}:${entry.column}:${entry.name}:${entry.parent}`;
  if (!seenCalls.has(key)) {
    seenCalls.add(key);
    callResults.push(entry);
  }
}

/** Function-like Babel node types that define local call-graph scope. */
const _FUNC_NODE_TYPES = new Set([
  "FunctionDeclaration",
  "FunctionExpression",
  "ArrowFunctionExpression",
  "ClassMethod",
  "ClassPrivateMethod",
  "ObjectMethod",
]);

/** Iteratively collect call sites without a depth cutoff or JS stack growth. */
function walkCalls(root, initialName) {
  const pending = [{node: root, fnName: initialName}];
  while (pending.length) {
    const {node, fnName} = pending.pop();
    if (!node || typeof node !== "object") continue;
    if (node.type === "VariableDeclarator" && isFunctionLike(node.init)) {
      pending.push({node: node.init.body || node.init, fnName: nameFor(node.id)});
      continue;
    }
    if (node.type === "CallExpression" || node.type === "OptionalCallExpression") {
      const callee = calleeLabel(node.callee) || clean(slice(node.callee));
      const dynamic = !isStaticCallee(node.callee);
      if (callee) addCall({name: callee, type: "call", parent: fnName || "",
        signature: `${callee}(...)`, docstring: "", line: lineFor(node),
        column: node.loc?.start ? Array.from((sourceLines[node.loc.start.line - 1] || "").slice(0, node.loc.start.column)).length : null, callee, dynamic,
        inside: fnName || "", evidence: `${callee}(...)`});
    }
    const next = [];
    for (const key of Object.keys(node)) {
      if (["leadingComments", "trailingComments", "loc", "start", "end", "errors"].includes(key)) continue;
      const child = node[key];
      const items = Array.isArray(child) ? child : [child];
      for (const item of items) {
        if (!item || typeof item !== "object" || !item.type) continue;
        if (_FUNC_NODE_TYPES.has(item.type)) {
          const childName = item.id ? nameFor(item.id) : item.key ? nameFor(item.key) : fnName || "anonymous";
          next.push({node: item.body || item, fnName: childName});
        } else next.push({node: item, fnName});
      }
    }
    for (let i = next.length - 1; i >= 0; i--) pending.push(next[i]);
  }
}

/** Extract class and method entries from a class declaration node. */
function processClass(node, comments, span = node) {
  const className = nameFor(node.id) || "AnonymousClass";
  add({
    name: className,
    type: "class",
    parent: "",
    signature: classSignature(node, className),
    docstring: docSummary(node.leadingComments || comments),
    line: lineFor(node),
    start_line: lineFor(span),
    end_line: span?.loc?.end?.line ?? null,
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
        start_line: lineFor(member),
        end_line: member.loc?.end?.line ?? null,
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
        start_line: lineFor(member),
        end_line: member.loc?.end?.line ?? null,
      });
    }
  }
}

/** Extract function/constant entries from one variable declaration. */
function processVariableDeclaration(node, comments, span = node) {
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
        start_line: lineFor(span),
        end_line: span?.loc?.end?.line ?? null,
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
        start_line: lineFor(span),
        end_line: span?.loc?.end?.line ?? null,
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
        start_line: lineFor(span),
        end_line: span?.loc?.end?.line ?? null,
      });
    }
  }
}

/** Process one statement node and dispatch to the appropriate extractor. */
function processStatement(node, inheritedComments = [], span = node) {
  if (!node) {
    return;
  }

  if (node.type === "ExportNamedDeclaration" || node.type === "ExportDefaultDeclaration") {
    processStatement(node.declaration, node.leadingComments || inheritedComments, node);
    return;
  }

  if (node.type === "ClassDeclaration") {
    processClass(node, inheritedComments, span);
    return;
  }

  if (node.type === "FunctionDeclaration" || node.type === "TSDeclareFunction") {
    const name = nameFor(node.id) || "anonymous";
    add({
      name,
      type: "function",
      parent: "",
      signature: functionSignature(node, name),
      docstring: docSummary(node.leadingComments || inheritedComments),
      line: lineFor(node),
    start_line: lineFor(span),
    end_line: span?.loc?.end?.line ?? null,
    });
    return;
  }

  if (["TSEnumDeclaration", "TSInterfaceDeclaration", "TSTypeAliasDeclaration"].includes(node.type)) {
    const name = nameFor(node.id);
    const type = {TSEnumDeclaration: "enum", TSInterfaceDeclaration: "interface", TSTypeAliasDeclaration: "type-alias"}[node.type];
    add({name, type, parent: "", signature: clean(slice(node).split("{")[0]),
      docstring: docSummary(node.leadingComments || inheritedComments), line: lineFor(node),
      start_line: lineFor(span), end_line: span?.loc?.end?.line ?? null});
    return;
  }

  if (node.type === "VariableDeclaration") {
    processVariableDeclaration(node, inheritedComments, span);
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

// ── Collect call graph from named function bodies ───────────────────────────
function collectStatementCalls(statement) {
  const node = ["ExportNamedDeclaration", "ExportDefaultDeclaration"].includes(statement.type)
    ? statement.declaration : statement;
  if (!node) return;
  if (_FUNC_NODE_TYPES.has(node.type)) {
    walkCalls(node.body || node, node.id ? nameFor(node.id) : "anonymous", 0);
  } else if (node.type === "ClassDeclaration") {
    for (const member of node.body?.body || []) {
      const name = nameFor(member.key || member.id);
      if (_FUNC_NODE_TYPES.has(member.type)) {
        walkCalls(member.body || member, name, 0);
      } else if (isFunctionLike(member.value)) {
        walkCalls(member.value.body || member.value, name, 0);
      } else if (member.value) {
        walkCalls(member.value, null, 0);
      }
    }
  } else if (node.type === "VariableDeclaration") {
    for (const decl of node.declarations || []) {
      if (isFunctionLike(decl.init)) {
        walkCalls(decl.init.body || decl.init, nameFor(decl.id), 0);
      } else if (decl.init) {
        walkCalls(decl.init, null, 0);
      }
    }
  } else {
    walkCalls(node, null, 0);
  }
}
for (const node of ast.program.body || []) collectStatementCalls(node);

// Top-level extraction above retains its historical output. Walk nested named
// declarations too, recording their lexical parent and complete statement span.
function collectNested(root, initialScope = []) {
  const pending = [{node: root, scope: initialScope}];
  while (pending.length) {
    const {node, scope} = pending.pop();
    if (!node || typeof node !== "object") continue;
    if (["ExportNamedDeclaration", "ExportDefaultDeclaration"].includes(node.type)) {
      pending.push({node: node.declaration, scope});
      continue;
    }
    if (node.type === "FunctionDeclaration") {
      const name = nameFor(node.id) || "anonymous";
      if (scope.length) add({name, type: "function", parent: scope.join("."),
        signature: functionSignature(node, name), docstring: docSummary(node.leadingComments),
        line: lineFor(node), start_line: lineFor(node), end_line: node.loc?.end?.line ?? null, nested: true});
      pending.push({node: node.body, scope: [...scope, name]});
      continue;
    }
    if (node.type === "ClassDeclaration") {
      const name = nameFor(node.id) || "AnonymousClass";
      const classScope = [...scope, name];
      if (scope.length) add({name, type: "class", parent: scope.join("."),
        signature: classSignature(node, name), docstring: docSummary(node.leadingComments),
        line: lineFor(node), start_line: lineFor(node), end_line: node.loc?.end?.line ?? null, nested: true});
      const next = [];
      for (const member of node.body?.body || []) {
        const memberName = nameFor(member.key || member.id);
        const callable = _FUNC_NODE_TYPES.has(member.type) ? member : isFunctionLike(member.value) ? member.value : null;
        if (callable && memberName) {
          if (scope.length) add({name: memberName, type: "method", parent: classScope.join("."),
            signature: callable === member ? methodSignature(member, memberName) : arrowSignature(memberName, callable),
            docstring: docSummary(member.leadingComments), line: lineFor(member),
            start_line: lineFor(member), end_line: member.loc?.end?.line ?? null, nested: true});
          next.push({node: callable.body, scope: [...classScope, memberName]});
        } else next.push({node: member.value, scope: classScope});
      }
      for (let i = next.length - 1; i >= 0; i--) pending.push(next[i]);
      continue;
    }
    if (node.type === "VariableDeclaration") {
      const next = [];
      for (const decl of node.declarations || []) {
        if (isFunctionLike(decl.init)) {
          const name = nameFor(decl.id);
          if (scope.length && name) add({name, type: "function", parent: scope.join("."),
            signature: decl.init.type === "FunctionExpression" ? functionSignature(decl.init, name) : arrowSignature(name, decl.init),
            docstring: docSummary(decl.leadingComments || node.leadingComments), line: lineFor(decl),
            start_line: lineFor(node), end_line: node.loc?.end?.line ?? null, nested: true});
          next.push({node: decl.init.body, scope: [...scope, name]});
        } else next.push({node: decl.init, scope});
      }
      for (let i = next.length - 1; i >= 0; i--) pending.push(next[i]);
      continue;
    }
    const next = [];
    for (const [key, child] of Object.entries(node)) {
      if (["loc", "start", "end", "leadingComments", "trailingComments", "innerComments", "errors"].includes(key)) continue;
      const items = Array.isArray(child) ? child : [child];
      for (const item of items) if (item?.type) next.push({node: item, scope});
    }
    for (let i = next.length - 1; i >= 0; i--) pending.push(next[i]);
  }
}
for (const node of ast.program.body || []) collectNested(node);

results.sort((left, right) => left.line - right.line || left.name.localeCompare(right.name));
return { defs: results, calls: callResults };
}

const mode = process.argv[2];
if (!mode) {
  console.log(JSON.stringify({ error: "Missing file path argument" }));
  process.exitCode = 1;
} else if (mode === "--batch") {
  try {
    const paths = JSON.parse(fs.readFileSync(0, "utf8"));
    if (!Array.isArray(paths) || paths.some((path) => typeof path !== "string")) {
      throw new Error("Batch input must be an array of file paths");
    }
    const reports = paths.map((path) => {
      try { return parseSource(path); }
      catch (error) { return { error: error instanceof Error ? error.message : String(error) }; }
    });
    console.log(JSON.stringify(reports));
  } catch (error) {
    console.log(JSON.stringify({ error: error instanceof Error ? error.message : String(error) }));
    process.exitCode = 1;
  }
} else {
  try { console.log(JSON.stringify(parseSource(mode))); }
  catch (error) {
    console.log(JSON.stringify({ error: error instanceof Error ? error.message : String(error) }));
    process.exitCode = 1;
  }
}
