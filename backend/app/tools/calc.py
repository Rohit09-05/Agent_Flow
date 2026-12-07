"""
calculator tool: safe arithmetic expression evaluator using Python's AST.
Never calls eval() — walks the AST manually to allow only safe nodes.
"""
from __future__ import annotations

import ast
import math
import operator as op
from typing import Any

from app.tools.registry import tool_registry

# Allowed binary and unary operators
_BIN_OPS: dict[type, Any] = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.Pow: op.pow,
    ast.Mod: op.mod,
    ast.FloorDiv: op.floordiv,
}
_UNARY_OPS: dict[type, Any] = {
    ast.USub: op.neg,
    ast.UAdd: op.pos,
}
# Allowed math functions
_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "ceil": math.ceil,
    "floor": math.floor,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "pi": math.pi,
    "e": math.e,
}


def _eval_node(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Disallowed constant type: {type(node.value)}")
    if isinstance(node, ast.BinOp):
        fn = _BIN_OPS.get(type(node.op))
        if fn is None:
            raise ValueError(f"Disallowed operator: {type(node.op).__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        # Guard against giant exponents
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large")
        return fn(left, right)
    if isinstance(node, ast.UnaryOp):
        fn = _UNARY_OPS.get(type(node.op))
        if fn is None:
            raise ValueError(f"Disallowed unary operator: {type(node.op).__name__}")
        return fn(_eval_node(node.operand))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only simple function calls are allowed")
        func_name = node.func.id
        func = _SAFE_FUNCS.get(func_name)
        if func is None:
            raise ValueError(f"Disallowed function: {func_name!r}")
        args = [_eval_node(a) for a in node.args]
        return func(*args)
    if isinstance(node, ast.Name):
        val = _SAFE_FUNCS.get(node.id)
        if val is None:
            raise ValueError(f"Disallowed name: {node.id!r}")
        return val
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    raise ValueError(f"Disallowed AST node: {type(node).__name__}")


@tool_registry.register
def calculator(expression: str) -> str:
    """Evaluate a safe arithmetic expression and return the numeric result.

    expression: A mathematical expression using +, -, *, /, **, %, and common math functions.
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _eval_node(tree)
        return str(result)
    except Exception as exc:
        return f"ERROR: {exc}"
