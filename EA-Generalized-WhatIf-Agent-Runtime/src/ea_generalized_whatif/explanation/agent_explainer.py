"""Generate a grounded explanation from a locked result contract."""

from __future__ import annotations

import json
from typing import Any, Mapping

from ..agent_client import CortexAgentClient, extract_text
from ..calculation import LockedResult
from ..errors import ExplanationError
from ..registry import RegistryStore
from .numeric_guard import NumericDriftGuard


class AgentExplainer:
    def __init__(
        self,
        agent: CortexAgentClient,
        registries: RegistryStore,
        numeric_guard: NumericDriftGuard | None = None,
    ):
        self.agent = agent
        self.registries = registries
        self.numeric_guard = numeric_guard or NumericDriftGuard()

    def build_prompt(
        self, plan: Mapping[str, Any], locked: LockedResult
    ) -> str:
        if not locked.verify():
            raise ExplanationError("Locked result changed before explanation")
        metric_definitions = [
            self.registries.get("metrics", metric_id) for metric_id in plan["metrics"]
        ]
        formula_definitions = [
            self.registries.get("formulas", formula_id)
            for formula_id in plan["formula_ids"]
        ]
        context = {
            "validated_plan": dict(plan),
            "locked_result": locked.as_dict(),
            "metric_definitions": metric_definitions,
            "formula_definitions": formula_definitions,
        }
        return f"""You are the explanation stage of a governed EA what-if application.

Explain only the supplied lens and metrics in plain business language. Treat the
locked result as immutable. Do not recalculate, replace, infer, or introduce any
number. Use every important number exactly as supplied, including its evidence label.
Clearly separate committed target-term value from annualized value. State that an
unavailable behavioral result is unavailable. Include assumptions, limitations, data
quality concerns, and formula meaning. Do not include implementation details or SQL.

GOVERNED CONTEXT:
{json.dumps(context, indent=2, default=str)}
"""

    def explain(
        self, connection: Any, plan: Mapping[str, Any], locked: LockedResult
    ) -> tuple[str, dict[str, Any]]:
        response = self.agent.run_sql(connection, self.build_prompt(plan, locked))
        explanation = extract_text(response)
        if not explanation:
            raise ExplanationError("Agent explanation response contains no text")
        self.numeric_guard.validate(explanation, locked)
        if not locked.verify():
            raise ExplanationError("Locked result changed during explanation")
        return explanation, response
