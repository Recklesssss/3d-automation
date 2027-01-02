"""Static undefined-name audit for the Blender builder modules.

Regression: splitting blender_build.py into build_parts.py
moved _torso_weights without its torso_skin_weights_at import.
Pure-Python tests passed (bpy modules are never imported here)
and the build crashed in Blender at step 07 with NameError.
This AST scope check catches that class without Blender:
every loaded name must resolve to a binding in an enclosing
scope, an import, or a builtin; names loaded by code that runs
at import time (module level, class bodies, decorators,
defaults) must also be bound before that point.
"""

import ast
import builtins
import glob
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_BUILTINS = set(dir(builtins)) | {
    "__name__", "__file__", "__doc__", "__package__",
    "__loader__", "__spec__", "__builtins__", "__cached__",
    "__annotations__",
}


class _Scope:
    def __init__(self, kind, parent):
        self.kind = kind
        self.parent = parent
        self.bindings = {}          # name -> first bind line
        self.loads = []             # (name, line, col)
        self.globals = set()
        self.nonlocals = set()
        self.star = False
        self.children = []
        if parent is not None:
            parent.children.append(self)

    def bind(self, name, line):
        self.bindings.setdefault(name, line)


class _Checker(ast.NodeVisitor):
    def __init__(self, tree):
        self.tree = tree
        self.module = _Scope("module", None)
        self.scope = self.module
        self.cur_stmt = 0
        self.immediate_loads = []   # (name, line, col, stmt index)
        self.stmt_bindings = []     # module names bound by stmt i
        self.future_annotations = any(
            isinstance(n, ast.ImportFrom) and n.module == "__future__"
            and any(a.name == "annotations" for a in n.names)
            for n in tree.body)

    def run(self):
        for i, stmt in enumerate(self.tree.body):
            self.cur_stmt = i
            self.visit(stmt)
            self.stmt_bindings.append(set(self.module.bindings))
        return self._report()

    # -- binding helpers -------------------------------------------
    def _bind_target(self, target, scope=None):
        scope = scope or self.scope
        if isinstance(target, ast.Name):
            scope.bind(target.id, target.lineno)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._bind_target(elt, scope)
        elif isinstance(target, ast.Starred):
            self._bind_target(target.value, scope)
        else:                       # Subscript/Attribute: loads
            self.visit(target)

    def _push(self, kind):
        self.scope = _Scope(kind, self.scope)
        return self.scope

    def _pop(self):
        self.scope = self.scope.parent

    # -- leaves -----------------------------------------------------
    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self.scope.loads.append((node.id, node.lineno,
                                     node.col_offset))
            scope, immediate = self.scope, True
            while scope is not None and scope.kind != "module":
                if scope.kind == "function":
                    immediate = False
                    break
                scope = scope.parent
            if immediate:
                self.immediate_loads.append(
                    (node.id, node.lineno, node.col_offset,
                     self.cur_stmt))
        elif isinstance(node.ctx, ast.Store):
            if (self.scope.kind == "function"
                    and node.id in self.scope.globals):
                self.module.bind(node.id, node.lineno)
            else:
                self.scope.bind(node.id, node.lineno)

    def visit_Import(self, node):
        for alias in node.names:
            self.scope.bind(alias.asname or alias.name.split(".")[0],
                            node.lineno)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            if alias.name == "*":
                self.scope.star = True
            else:
                self.scope.bind(alias.asname or alias.name,
                                node.lineno)

    def visit_Global(self, node):
        self.scope.globals.update(node.names)

    def visit_Nonlocal(self, node):
        self.scope.nonlocals.update(node.names)

    def visit_NamedExpr(self, node):
        self.visit(node.value)
        scope = self.scope
        while scope.kind == "comprehension":
            scope = scope.parent
        if isinstance(node.target, ast.Name):
            scope.bind(node.target.id, node.lineno)

    def visit_AnnAssign(self, node):
        if not self.future_annotations:
            self.visit(node.annotation)
        if node.value is not None:
            self.visit(node.value)
        if isinstance(node.target, ast.Name):
            # Bare module/class annotation binds nothing at runtime;
            # a bare local annotation still makes the name local.
            if node.value is not None or self.scope.kind == "function":
                self.scope.bind(node.target.id, node.lineno)
        else:
            self.visit(node.target)

    def visit_ExceptHandler(self, node):
        if node.type is not None:
            self.visit(node.type)
        if node.name:
            self.scope.bind(node.name, node.lineno)
        for stmt in node.body:
            self.visit(stmt)

    # match-pattern bindings
    def visit_MatchAs(self, node):
        if node.pattern is not None:
            self.visit(node.pattern)
        if node.name:
            self.scope.bind(node.name, node.lineno)

    def visit_MatchStar(self, node):
        if node.name:
            self.scope.bind(node.name, node.lineno)

    def visit_MatchMapping(self, node):
        for key in node.keys:
            self.visit(key)
        for pattern in node.patterns:
            self.visit(pattern)
        if node.rest:
            self.scope.bind(node.rest, node.lineno)

    # -- scopes -----------------------------------------------------
    def _args_loads(self, args):
        for default in args.defaults:
            self.visit(default)
        for default in args.kw_defaults:
            if default is not None:
                self.visit(default)
        if not self.future_annotations:
            params = args.posonlyargs + args.args + args.kwonlyargs
            if args.vararg:
                params = params + [args.vararg]
            if args.kwarg:
                params = params + [args.kwarg]
            for param in params:
                if param.annotation is not None:
                    self.visit(param.annotation)

    @staticmethod
    def _bind_args(args, scope):
        for param in args.posonlyargs + args.args + args.kwonlyargs:
            scope.bind(param.arg, 0)
        if args.vararg:
            scope.bind(args.vararg.arg, 0)
        if args.kwarg:
            scope.bind(args.kwarg.arg, 0)

    def _function(self, node):
        for decorator in node.decorator_list:
            self.visit(decorator)
        self._args_loads(node.args)
        if node.returns is not None and not self.future_annotations:
            self.visit(node.returns)
        self.scope.bind(node.name, node.lineno)
        self._bind_args(node.args, self._push("function"))
        for stmt in node.body:
            self.visit(stmt)
        self._pop()

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_Lambda(self, node):
        self._args_loads(node.args)
        self._bind_args(node.args, self._push("function"))
        self.visit(node.body)
        self._pop()

    def visit_ClassDef(self, node):
        for decorator in node.decorator_list:
            self.visit(decorator)
        for base in node.bases:
            self.visit(base)
        for keyword in node.keywords:
            self.visit(keyword)
        self.scope.bind(node.name, node.lineno)
        self._push("class")
        for stmt in node.body:
            self.visit(stmt)
        self._pop()

    def _comprehension(self, node, elts):
        generators = node.generators
        self.visit(generators[0].iter)   # enclosing scope
        scope = self._push("comprehension")
        for i, gen in enumerate(generators):
            if i:
                self.visit(gen.iter)
            self._bind_target(gen.target, scope)
            for cond in gen.ifs:
                self.visit(cond)
        for elt in elts:
            self.visit(elt)
        self._pop()

    def visit_ListComp(self, node):
        self._comprehension(node, [node.elt])

    def visit_SetComp(self, node):
        self._comprehension(node, [node.elt])

    def visit_GeneratorExp(self, node):
        self._comprehension(node, [node.elt])

    def visit_DictComp(self, node):
        self._comprehension(node, [node.key, node.value])

    # -- resolution -------------------------------------------------
    def _resolves(self, scope, name):
        if name in _BUILTINS:
            return True
        crossed_function = False
        while scope is not None:
            if scope.kind == "function" and name in scope.globals:
                return name in self.module.bindings or self.module.star
            if scope.kind == "function" and name in scope.nonlocals:
                scope = scope.parent
                continue
            if scope.kind == "class" and crossed_function:
                scope = scope.parent   # methods skip class scope
                continue
            if name in scope.bindings or scope.star:
                return True
            if scope.kind == "function":
                crossed_function = True
            scope = scope.parent
        return False

    def _report(self):
        problems = []
        stack = [self.module]
        while stack:
            scope = stack.pop()
            stack.extend(scope.children)
            for name, line, col in scope.loads:
                if not self._resolves(scope, name):
                    problems.append((line, col, name, "undefined"))
        # Import-time loads must be bound by an earlier top-level
        # statement (or earlier in the same statement, e.g. a
        # class body or loop target); a module name first bound
        # on a later line is a NameError at import.
        for name, line, col, idx in self.immediate_loads:
            if name in _BUILTINS:
                continue
            previous = self.stmt_bindings[idx - 1] if idx else set()
            if name in previous:
                continue
            bind_line = self.module.bindings.get(name)
            if bind_line is None or bind_line < line:
                continue    # comprehension/class local, or bound
            problems.append((line, col, name,
                             "used before module-level definition"))
        return sorted(set(problems))


def undefined_names(source):
    """[(line, col, name, kind)] for names that would NameError."""
    return _Checker(ast.parse(source)).run()


class BuilderUndefinedNameTests(unittest.TestCase):
    def test_builder_modules_have_no_undefined_names(self):
        # The bpy modules pure-Python tests cannot import: a
        # missing import here only crashes inside Blender.
        for name in ("blender_build.py", "build_parts.py"):
            path = os.path.join(ROOT, "character_factory", name)
            with open(path, encoding="utf-8") as fh:
                problems = undefined_names(fh.read())
            self.assertEqual(
                problems, [],
                f"{name}: " + "; ".join(
                    f"line {line}: {kind} {nm!r}"
                    for line, _col, nm, kind in problems))

    def test_package_modules_have_no_undefined_names(self):
        paths = sorted(glob.glob(
            os.path.join(ROOT, "character_factory", "*.py")))
        self.assertGreater(len(paths), 2)
        for path in paths:
            with open(path, encoding="utf-8") as fh:
                problems = undefined_names(fh.read())
            self.assertEqual(
                problems, [],
                f"{os.path.basename(path)}: {problems}")

    def test_checker_catches_missing_import_class(self):
        # The exact regression shape: helper moved, import not.
        source = (
            "def _torso_weights(m, z):\n"
            "    return torso_skin_weights_at(m, z)\n")
        problems = undefined_names(source)
        self.assertEqual([p[2] for p in problems],
                         ["torso_skin_weights_at"])
        # ...and passes once the import is present.
        self.assertEqual(undefined_names(
            "from character_factory.wardrobe import "
            "torso_skin_weights_at\n" + source), [])

    def test_checker_catches_import_time_and_scope_errors(self):
        source = (
            "x = later + 1\n"                 # use before def
            "later = 1\n"
            "def f(a=missing_default):\n"     # default evaluated now
            "    return a + missing_global\n"
            "class C:\n"
            "    val = 1\n"
            "    def m(self):\n"
            "        return val\n"            # class scope invisible
            "items = [i + q for i in range(3)]\n")
        names = {p[2] for p in undefined_names(source)}
        self.assertEqual(names, {"later", "missing_default",
                                 "missing_global", "val", "q"})

    def test_checker_accepts_valid_scopes(self):
        source = (
            "import os\n"
            "CONST = [i * 2 for i in range(3)]\n"
            "def outer(step=CONST[0]):\n"
            "    total = step\n"
            "    def inner():\n"
            "        return total + len(os.sep)\n"
            "    return inner\n"
            "class C:\n"
            "    val = CONST[1]\n"
            "    def m(self):\n"
            "        return self.val\n")
        self.assertEqual(undefined_names(source), [])


if __name__ == "__main__":
    unittest.main()
