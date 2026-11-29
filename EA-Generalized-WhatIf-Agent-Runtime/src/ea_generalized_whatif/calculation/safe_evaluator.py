"""Restricted arithmetic expression parser; deliberately does not use eval()."""

from __future__ import annotations

import ast
import math
import operator
from typing import Any, Mapping

from ..errors import ConfigurationError, CalculationUnavailable


_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


class SafeExpression:
    def __init__(self, expression: str, allowed_names: set[str]):
        self.expression = expression
        self.allowed_names = set(allowed_names)
        try:
            self.tree = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise ConfigurationError(f"Invalid formula expression: {expression!r}") from exc
        nodes = list(ast.walk(self.tree))
        if len(nodes) > 64:
            raise ConfigurationError("Formula expression is too complex")
        self._validate(self.tree)

    def _validate(self, node: ast.AST) -> None:
        if isinstance(node, ast.Expression):
            self._validate(node.body)
            return
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
            self._validate(node.left)
            self._validate(node.right)
            return
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
            self._validate(node.operand)
            return
        if isinstance(node, ast.Name):
            if node.id not in self.allowed_names:
                raise ConfigurationError(
                    f"Formula uses undeclared input name: {node.id}"
                )
            return
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ConfigurationError("Formula constants must be numeric")
            return
        raise ConfigurationError(
            f"Formula contains prohibited syntax: {type(node).__name__}"
        )

    def evaluate(self, inputs: Mapping[str, Any]) -> float:
        missing = self.allowed_names - set(inputs)
        extra = set(inputs) - self.allowed_names
        if missing:
            raise CalculationUnavailable(
                f"Formula inputs are missing: {', '.join(sorted(missing))}"
            )
        if extra:
            raise CalculationUnavailable(
                f"Formula received unexpected inputs: {', '.join(sorted(extra))}"
            )
        normalized: dict[str, float] = {}
        for name, value in inputs.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise CalculationUnavailable(f"Formula input {name} is not numeric")
            number = float(value)
            if not math.isfinite(number):
                raise CalculationUnavailable(f"Formula input {name} is not finite")
            normalized[name] = number
        try:
            result = float(self._evaluate_node(self.tree.body, normalized))
        except ZeroDivisionError as exc:
            raise CalculationUnavailable("Formula division by zero") from exc
        if not math.isfinite(result):
            raise CalculationUnavailable("Formula result is not finite")
        return result

    def _evaluate_node(self, node: ast.AST, inputs: Mapping[str, float]) -> float:
        if isinstance(node, ast.BinOp):
            operation = _BINARY_OPERATORS[type(node.op)]
            return operation(
                self._evaluate_node(node.left, inputs),
                self._evaluate_node(node.right, inputs),
            )
        if isinstance(node, ast.UnaryOp):
            operation = _UNARY_OPERATORS[type(node.op)]
            return operation(self._evaluate_node(node.operand, inputs))
        if isinstance(node, ast.Name):
            return inputs[node.id]
        if isinstance(node, ast.Constant):
            return float(node.value)
        raise AssertionError(f"Unexpected validated AST node: {type(node).__name__}")
