"""Validate an Agent-selected plan against approved registries."""

from __future__ import annotations

import copy
import math
from typing import Any, Mapping

from jsonschema import ValidationError, validate

from ..contracts import PLAN_SCHEMA
from ..errors import PlanningError, UnsupportedScenarioError
from ..registry import RegistryStore


ALLOWED_ASSUMPTIONS = {
    "customer_count_change_pct",
    "customer_size_change_pct",
}


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PlanningError(f"{label} must be numeric")
    number = float(value)
    if not math.isfinite(number):
        raise PlanningError(f"{label} must be finite")
    return number


class PlanValidator:
    def __init__(self, registries: RegistryStore):
        self.registries = registries

    def validate(
        self,
        plan: Mapping[str, Any],
        assumptions: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        normalized = self._normalize_agent_shape(plan)
        try:
            validate(normalized, PLAN_SCHEMA)
        except ValidationError as exc:
            raise PlanningError(f"Planning contract validation failed: {exc.message}") from exc

        status = normalized["status"]
        if status == "unsupported":
            raise UnsupportedScenarioError(
                str(normalized.get("reason") or "Question is not supported")
            )
        if status == "needs_clarification":
            questions = normalized.get("clarifications") or []
            raise PlanningError(
                "Question requires clarification: " + "; ".join(map(str, questions))
            )

        capability = self.registries.get(
            "capabilities", normalized["scenario_capability_id"]
        )
        if normalized["lens"] != capability["lens"]:
            raise PlanningError("Plan lens is not allowed by the selected capability")

        metrics = normalized["metrics"]
        if not metrics:
            raise PlanningError("At least one metric is required")
        unsupported_metrics = set(metrics) - set(capability["supported_metrics"])
        if unsupported_metrics:
            raise PlanningError(
                f"Unsupported metrics: {', '.join(sorted(unsupported_metrics))}"
            )

        formula_ids = set(normalized["formula_ids"])
        allowed_formulas = set(capability["allowed_formula_ids"])
        required_formulas = set(capability["required_formula_ids"])
        if not formula_ids.issubset(allowed_formulas):
            raise PlanningError(
                "Plan selected formulas outside the capability allowlist"
            )
        if not required_formulas.issubset(formula_ids):
            raise PlanningError("Plan is missing a required formula")
        for formula_id in formula_ids:
            self.registries.get("formulas", formula_id)

        levers = normalized["levers"]
        if set(levers) != {capability["lever"]}:
            raise PlanningError("Plan must contain exactly the capability lever")
        lever_definition = self.registries.get("levers", capability["lever"])
        lever_value = levers[capability["lever"]]
        if not isinstance(lever_value, dict):
            raise PlanningError("Lever value must be an object")
        if set(lever_value) != {"baseline_months", "target_months"}:
            raise PlanningError(
                "Duration lever requires only baseline_months and target_months"
            )
        for field in ("baseline_months", "target_months"):
            number = _finite_number(lever_value[field], field)
            if not lever_definition["minimum"] <= number <= lever_definition["maximum"]:
                raise PlanningError(f"{field} is outside the approved range")
            lever_value[field] = number
        if lever_value["baseline_months"] == lever_value["target_months"]:
            raise PlanningError("Baseline and target durations must differ")

        normalized["filters"] = self._validate_filters(normalized["filters"])
        policy = normalized.get("customer_policy") or capability[
            "default_customer_policy"
        ]
        if policy not in capability["customer_policies"]:
            raise PlanningError(f"Unsupported customer policy: {policy}")
        normalized["customer_policy"] = policy

        assumptions = dict(assumptions or {})
        unknown_assumptions = set(assumptions) - ALLOWED_ASSUMPTIONS
        if unknown_assumptions:
            raise PlanningError(
                f"Unsupported assumptions: {', '.join(sorted(unknown_assumptions))}"
            )
        for key, value in assumptions.items():
            number = _finite_number(value, key)
            if number < -100 or number > 1000:
                raise PlanningError(f"{key} is outside the approved range -100..1000")
        percentage_formula = capability["formula_roles"]["percentage_adjustment"]
        if assumptions and percentage_formula not in formula_ids:
            raise PlanningError(
                "Explicit percentage assumptions require the registered percentage-adjustment formula"
            )
        if not assumptions and percentage_formula in formula_ids:
            raise PlanningError(
                "The percentage-adjustment formula requires an explicit application assumption"
            )
        if normalized.get("clarifications"):
            raise PlanningError("A supported executable plan cannot contain clarifications")
        return normalized

    @staticmethod
    def _normalize_agent_shape(plan: Mapping[str, Any]) -> dict[str, Any]:
        """Normalize narrowly defined equivalent Agent JSON before validation."""
        normalized = copy.deepcopy(dict(plan))
        levers = normalized.get("levers")
        if isinstance(levers, list):
            converted: dict[str, dict[str, Any]] = {}
            allowed_fields = {"id", "baseline_months", "target_months"}
            for item in levers:
                if not isinstance(item, dict) or set(item) != allowed_fields:
                    raise PlanningError(
                        "Lever list items must contain exactly id, baseline_months, and target_months"
                    )
                lever_id = item["id"]
                if not isinstance(lever_id, str) or not lever_id:
                    raise PlanningError("Lever list item has an invalid id")
                if lever_id in converted:
                    raise PlanningError(f"Duplicate lever ID: {lever_id}")
                converted[lever_id] = {
                    "baseline_months": item["baseline_months"],
                    "target_months": item["target_months"],
                }
            normalized["levers"] = converted
        if normalized.get("filters") == []:
            normalized["filters"] = {}
        return normalized

    def _validate_filters(self, filters: Any) -> dict[str, Any]:
        if not isinstance(filters, dict):
            raise PlanningError("Filters must be an object")
        normalized: dict[str, Any] = {}
        for filter_id, value in filters.items():
            definition = self.registries.get("filters", filter_id)
            expected = definition["data_type"]
            if expected == "string" and not isinstance(value, str):
                raise PlanningError(f"Filter {filter_id} must be a string")
            if isinstance(value, (dict, list)) or value is None:
                raise PlanningError(f"Filter {filter_id} has an unsupported value")
            normalized[filter_id] = value
        return normalized
