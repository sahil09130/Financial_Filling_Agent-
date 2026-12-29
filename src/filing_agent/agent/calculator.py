"""Safe arithmetic over named figures. No `eval`: only + - * / and brackets."""

import ast
import operator
from collections.abc import Callable

OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
# The only literal allowed, for percentages. Every other number must be a named figure.
CONSTANTS = {100}


class CalculationError(ValueError):
    pass


def calculate(expression: str, figures: dict[str, float]) -> float:
    if len(expression) > 200:
        raise CalculationError("The expression is too long")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        raise CalculationError(f"Not an arithmetic expression: {expression!r}") from None
    used: set[str] = set()

    def walk(node: ast.expr) -> float:
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            try:
                return OPERATORS[type(node.op)](walk(node.left), walk(node.right))
            except ZeroDivisionError:
                raise CalculationError("Division by zero") from None
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        if isinstance(node, ast.Name):
            if node.id not in figures:
                raise CalculationError(f"Unknown figure {node.id!r}")
            used.add(node.id)
            return figures[node.id]
        if isinstance(node, ast.Constant) and node.value in CONSTANTS:
            return float(node.value)
        raise CalculationError("Use only figure names, 100, + - * / and brackets")

    result = walk(tree.body)
    if not used:
        raise CalculationError("The expression uses no figure")
    return result
