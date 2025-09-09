# current/src/utils/safe_eval.py

# Safe evaluator for tariff formulas.

#- Supports arithmetic, comparisons, boolean logic, and calls to a tiny whitelist of pure functions.
#- Blocks attribute access, subscripting, comprehensions, f-strings, lambdas, assignments, and anything that could lead to code execution or data access.

from __future__ import annotations

import ast
import math
from typing import Any, Mapping, Dict

# Allowed function whitelist
DEFAULT_FUNCTIONS: Dict[str, Any] = {
    # Pure builtins
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,

    # Selected math 
    "ceil": math.ceil,
    "floor": math.floor,
    "sqrt": math.sqrt,
   
}

# Allowed operators and guards
ALLOWED_BINOPS = {ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow, ast.FloorDiv}
ALLOWED_UNARYOPS = {ast.UAdd, ast.USub}
ALLOWED_BOOLOPS = {ast.And, ast.Or}
ALLOWED_CMP_OPS = {ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE}

MAX_ABS_NUMBER = 10**12
MAX_POW_EXPONENT = 10  # DoS guard


class UnsafeExpression(Exception):
    #Raised when expression uses a forbidden construct.


 def _ensure_number(x: Any) -> float:
    #Validate that a value is a number and within safe bounds.
    if isinstance(x, (int, float)):
        if abs(x) > MAX_ABS_NUMBER:
            raise UnsafeExpression(f"number too large: {x}")
        return x
    raise UnsafeExpression(f"non-numeric value: {type(x).__name__}")


class _Evaluator(ast.NodeVisitor):
    #AST visitor that safely evaluates allowed expressions.

    def __init__(
        self,
        variables: Mapping[str, Any],
        functions: Mapping[str, Any],
        depth_limit: int = 1000,
    ):
        self.vars = dict(variables or {})
        self.funcs = dict(functions or {})
        self.depth_limit = depth_limit
        self._depth = 0

    def generic_visit(self, node):
        raise UnsafeExpression(f"disallowed syntax: {node.__class__.__name__}")

    def eval(self, node: ast.AST) -> Any:
        self._depth += 1
        if self._depth > self.depth_limit:
            raise UnsafeExpression("expression too deep")
        try:
            return self.visit(node)
        finally:
            self._depth -= 1

    # Allowed node types 
    def visit_Expression(self, node: ast.Expression):
        return self.eval(node.body)

    def visit_Constant(self, node: ast.Constant):
        if isinstance(node.value, (int, float)):
            return _ensure_number(node.value)
        if isinstance(node.value, bool):
            return bool(node.value)
        raise UnsafeExpression("non-numeric constant not allowed")

    def visit_Name(self, node: ast.Name):
        if node.id.startswith("__"):
            raise UnsafeExpression("dunder names forbidden")
        if node.id in self.funcs:
            return self.funcs[node.id]  # function reference
        if node.id in self.vars:
            return _ensure_number(self.vars[node.id])
        raise UnsafeExpression(f"unknown name: {node.id}")

    def visit_UnaryOp(self, node: ast.UnaryOp):
        if type(node.op) not in ALLOWED_UNARYOPS:
            raise UnsafeExpression("unary op not allowed")
        operand = _ensure_number(self.eval(node.operand))
        return +operand if isinstance(node.op, ast.UAdd) else -operand

    def visit_BinOp(self, node: ast.BinOp):
        if type(node.op) not in ALLOWED_BINOPS:
            raise UnsafeExpression("binary op not allowed")
        left = _ensure_number(self.eval(node.left))
        right = _ensure_number(self.eval(node.right))
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_POW_EXPONENT:
                raise UnsafeExpression("exponent too large")
            return left**right
        raise UnsafeExpression("binop not implemented")

    def visit_BoolOp(self, node: ast.BoolOp):
        if type(node.op) not in ALLOWED_BOOLOPS:
            raise UnsafeExpression("boolean op not allowed")
        vals = [self.eval(v) for v in node.values]
        vals = [bool(v if isinstance(v, bool) else _ensure_number(v)) for v in vals]
        return all(vals) if isinstance(node.op, ast.And) else any(vals)

    def visit_Compare(self, node: ast.Compare):
        left = self.eval(node.left)
        ok = True
        prev = left
        for op, comp in zip(node.ops, node.comparators):
            if type(op) not in ALLOWED_CMP_OPS:
                raise UnsafeExpression("comparison op not allowed")
            right = self.eval(comp)
            a, b = _ensure_number(prev), _ensure_number(right)
            if isinstance(op, ast.Eq):
                ok = a == b
            elif isinstance(op, ast.NotEq):
                ok = a != b
            elif isinstance(op, ast.Lt):
                ok = a < b
            elif isinstance(op, ast.LtE):
                ok = a <= b
            elif isinstance(op, ast.Gt):
                ok = a > b
            elif isinstance(op, ast.GtE):
                ok = a >= b
            if not ok:
                break
            prev = right
        return ok

    def visit_IfExp(self, node: ast.IfExp):
        cond = self.eval(node.test)
        cond = bool(cond if isinstance(cond, bool) else _ensure_number(cond))
        return self.eval(node.body if cond else node.orelse)

    def visit_Call(self, node: ast.Call):
        if not isinstance(node.func, ast.Name):
            raise UnsafeExpression("only simple function calls allowed")
        fname = node.func.id
        if fname.startswith("__"):
            raise UnsafeExpression("dunder function forbidden")
        if fname not in self.funcs:
            raise UnsafeExpression(f"function '{fname}' not allowed")
        func = self.funcs[fname]
        args = [_ensure_number(self.eval(a)) for a in node.args]
        kwargs = (
            {kw.arg: _ensure_number(self.eval(kw.value)) for kw in node.keywords}
            if node.keywords
            else {}
        )
        return func(*args, **kwargs)

    # Explicitly forbidden constructs
    def visit_Attribute(self, node: ast.Attribute):
        raise UnsafeExpression("attribute access forbidden")

    def visit_Subscript(self, node: ast.Subscript):
        raise UnsafeExpression("subscription/indexing forbidden")

    def visit_List(self, node: ast.List):
        raise UnsafeExpression("lists are forbidden")

    def visit_Tuple(self, node: ast.Tuple):
        raise UnsafeExpression("tuples are forbidden")

    def visit_Dict(self, node: ast.Dict):
        raise UnsafeExpression("dicts are forbidden")

    def visit_ListComp(self, node: ast.ListComp):
        raise UnsafeExpression("comprehensions are forbidden")

    def visit_SetComp(self, node: ast.SetComp):
        raise UnsafeExpression("comprehensions are forbidden")

    def visit_DictComp(self, node: ast.DictComp):
        raise UnsafeExpression("comprehensions are forbidden")

    def visit_GeneratorExp(self, node: ast.GeneratorExp):
        raise UnsafeExpression("comprehensions are forbidden")

    def visit_Lambda(self, node: ast.Lambda):
        raise UnsafeExpression("lambdas are forbidden")

    def visit_Assign(self, node: ast.Assign):
        raise UnsafeExpression("assignment is forbidden")

    def visit_AugAssign(self, node: ast.AugAssign):
        raise UnsafeExpression("assignment is forbidden")

    def visit_JoinedStr(self, node: ast.JoinedStr):
        raise UnsafeExpression("f-strings are forbidden")

    def visit_FormattedValue(self, node: ast.FormattedValue):
        raise UnsafeExpression("f-strings are forbidden")


def safe_eval(
    expr: str,
    variables: Mapping[str, Any],
    functions: Mapping[str, Any] | None = None,
) -> Any:
    #Safely evaluate a restricted Python expression.
    if not isinstance(expr, str):
        raise UnsafeExpression("expression must be str")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise UnsafeExpression(f"syntax error: {e.msg}") from e
    evaluator = _Evaluator(variables, functions or DEFAULT_FUNCTIONS)
    return evaluator.eval(tree)
