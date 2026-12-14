"""
Safe math evaluator using AST parsing.
"""

import ast
import operator
import re

SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

def safe_eval_math(node):
    if isinstance(node, ast.Expression):
        return safe_eval_math(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)

    if isinstance(node, ast.UnaryOp):
        op = type(node.op)
        if op in SAFE_UNARY_OPS:
            return SAFE_UNARY_OPS[op](safe_eval_math(node.operand))

    if isinstance(node, ast.BinOp):
        op = type(node.op)
        if op in SAFE_BIN_OPS:
            left = safe_eval_math(node.left)
            right = safe_eval_math(node.right)

            if op is ast.Pow and abs(right) > 100:
                raise ValueError("Exponent too large")

            result = SAFE_BIN_OPS[op](left, right)
            if abs(result) > 1e100:
                raise ValueError("Result too large")
            return result

    raise ValueError("Unsupported expression")

MAX_MATH_EXPR_LENGTH = 200
MAX_MATH_AST_NODES = 60


def try_evaluate_math(text: str) -> str | None:
    """Evaluate simple arithmetic expressions safely."""
    if not text or len(text) > MAX_MATH_EXPR_LENGTH:
        return None
    cleaned = re.sub(
        r"^(what is|calculate|compute|solve)\s+",
        "",
        text.strip().lower()
    )
    cleaned = cleaned.rstrip("?.! ").strip()

    if not cleaned or not re.fullmatch(r"[0-9+\-*/().%\s]+", cleaned):
        return None

    if not any(char.isdigit() for char in cleaned):
        return None

    try:
        tree = ast.parse(cleaned, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > MAX_MATH_AST_NODES:
            return None
        result = safe_eval_math(tree)

        if not isinstance(result, (int, float)) or not (result == result):
            return None

        if float(result).is_integer():
            return str(int(result))

        return f"{result:.8g}"
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError):
        return None
