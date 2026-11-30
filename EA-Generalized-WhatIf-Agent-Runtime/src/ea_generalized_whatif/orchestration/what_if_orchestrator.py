"""Coordinate Agent planning, retrieval, calculation, locking, and explanation."""

from __future__ import annotations

from typing import Any, Mapping
import copy

from ..agent_client import CortexAgentClient
from ..assumptions import AssumptionResolver
from ..calculation import FormulaEngine, ResultBuilder
from ..config import RuntimeSettings
from ..data import GrowthDurationRepository, SnowflakeSession
from ..explanation import AgentExplainer
from ..errors import ExplanationRejected
from ..planning import AgentPlanner, PlanValidator
from ..registry import RegistryStore


class WhatIfOrchestrator:
    def __init__(self, settings: RuntimeSettings, registries: RegistryStore):
        self.settings = settings
        self.registries = registries
        self.agent = CortexAgentClient(settings)
        self.planner = AgentPlanner(self.agent, registries)
        self.validator = PlanValidator(registries)
        self.assumptions = AssumptionResolver(registries)
        self.repository = GrowthDurationRepository(settings, registries)
        self.formulas = FormulaEngine(registries)
        self.results = ResultBuilder(registries, self.formulas)
        self.explainer = AgentExplainer(self.agent, registries)

    def run(
        self,
        connection: Any,
        question: str,
        *,
        assumptions: Mapping[str, Any] | None = None,
        plan_override: Mapping[str, Any] | None = None,
        explain: bool = True,
        use_default_assumptions: bool = True,
    ) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("Question cannot be blank")
        raw_planning_response: dict[str, Any] | None = None
        if plan_override is None:
            proposed_plan, raw_planning_response = self.planner.plan(
                connection, question, assumptions
            )
        else:
            proposed_plan = dict(plan_override)
        explicit_assumptions = dict(assumptions or {})
        if explicit_assumptions:
            plan = self.validator.validate(proposed_plan, explicit_assumptions)
            resolved_assumptions, assumption_context = self.assumptions.resolve(
                plan,
                explicit_assumptions,
                use_registry_default=False,
            )
        else:
            plan = self.validator.validate(proposed_plan, {})
            resolved_assumptions, assumption_context = self.assumptions.resolve(
                plan,
                {},
                use_registry_default=use_default_assumptions,
            )
            if resolved_assumptions:
                plan_with_default = copy.deepcopy(plan)
                capability = self.registries.get(
                    "capabilities", plan["scenario_capability_id"]
                )
                percentage_formula = capability["formula_roles"][
                    assumption_context["formula_role"]
                ]
                if percentage_formula not in plan_with_default["formula_ids"]:
                    plan_with_default["formula_ids"].append(percentage_formula)
                plan = self.validator.validate(
                    plan_with_default, resolved_assumptions
                )
        session = SnowflakeSession(connection)
        data = self.repository.execute(session, plan)
        locked = self.results.build(
            question,
            plan,
            data,
            resolved_assumptions,
            assumption_context=assumption_context,
        )
        if not locked.verify():
            raise RuntimeError("Result failed integrity verification immediately after locking")

        explanation: str | None = None
        explanation_status = "not_requested"
        explanation_error: str | None = None
        raw_explanation_response: dict[str, Any] | None = None
        if explain:
            try:
                explanation, raw_explanation_response = self.explainer.explain(
                    connection, plan, locked
                )
                explanation_status = "complete"
            except ExplanationRejected as exc:
                explanation_status = "rejected"
                explanation_error = f"{type(exc).__name__}: {exc}"
                raw_explanation_response = exc.raw_response
            except Exception as exc:  # preserve governed numbers if explanation fails
                explanation_status = "unavailable"
                explanation_error = f"{type(exc).__name__}: {exc}"

        return {
            "plan": plan,
            "locked_result": locked.as_dict(),
            "explanation": {
                "status": explanation_status,
                "text": explanation,
                "error": explanation_error,
            },
            "diagnostics": {
                "planning_agent_called": plan_override is None,
                "explanation_agent_called": explain,
                "registry_fingerprint": self.registries.fingerprint,
                "raw_planning_response_available": raw_planning_response is not None,
                "raw_explanation_response_available": raw_explanation_response is not None,
                "assumption_source": assumption_context["source"],
            },
        }
