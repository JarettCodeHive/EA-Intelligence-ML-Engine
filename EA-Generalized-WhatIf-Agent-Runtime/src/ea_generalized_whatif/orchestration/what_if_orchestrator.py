"""Coordinate Agent planning, retrieval, calculation, locking, and explanation."""

from __future__ import annotations

from typing import Any, Mapping

from ..agent_client import CortexAgentClient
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
        plan = self.validator.validate(proposed_plan, assumptions)
        session = SnowflakeSession(connection)
        data = self.repository.execute(session, plan)
        locked = self.results.build(question, plan, data, assumptions)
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
            },
        }
