"""Execute versioned formulas loaded from the formula registry."""

from __future__ import annotations

from typing import Any, Mapping

from ..errors import CalculationUnavailable
from ..registry import RegistryStore
from .safe_evaluator import SafeExpression


class FormulaEngine:
    def __init__(self, registries: RegistryStore):
        self.registries = registries
        self._expressions: dict[str, SafeExpression] = {}
        for formula in registries.all("formulas"):
            self._expressions[formula["id"]] = SafeExpression(
                formula["expression"], set(formula["required_inputs"])
            )

    def execute(
        self, formula_id: str, inputs: Mapping[str, Any]
    ) -> tuple[float, dict[str, Any]]:
        formula = self.registries.get("formulas", formula_id)
        if formula["deprecated"]:
            raise CalculationUnavailable(f"Formula {formula_id} is deprecated")
        result = self._expressions[formula_id].evaluate(inputs)
        provenance = {
            "formula_id": formula_id,
            "version": formula["version"],
            "description": formula["description"],
            "inputs": dict(inputs),
            "output_unit": formula["output_unit"],
            "evidence_type": formula["evidence_type"],
            "approval_status": formula["approval_status"],
        }
        return result, provenance
