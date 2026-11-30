"""Generate a grounded explanation from a locked result contract."""

from __future__ import annotations

import json
from typing import Any, Mapping

from ..agent_client import CortexAgentClient, extract_text
from ..calculation import LockedResult
from ..errors import ExplanationError, ExplanationRejected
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
        payload = locked.payload
        explanation_view = {
            "status": payload["status"],
            "question": payload["question"],
            "scenario": payload["scenario"],
            "filters": payload["filters"],
            "metrics": payload["metrics"],
            "assumptions": payload["assumptions"],
            "assumption_context": payload["assumption_context"],
            "limitations": payload["limitations"],
            "data_quality": {
                "baseline_duration_rows": payload["data_quality"][
                    "baseline_duration_rows"
                ],
                "target_duration_rows": payload["data_quality"][
                    "target_duration_rows"
                ],
                "duration_date_mismatch_rows": payload["data_quality"][
                    "duration_date_mismatch_rows"
                ],
            },
            "formula_provenance": [
                {
                    "formula_id": item["formula_id"],
                    "version": item["version"],
                    "description": item["description"],
                    "metric": item["metric"],
                    "evidence_type": item["evidence_type"],
                }
                for item in payload["formula_provenance"]
            ],
            "simulation_provenance": payload["simulation_provenance"],
            "unavailable_scenario_metrics": payload[
                "unavailable_scenario_metrics"
            ],
        }
        context = {
            "validated_plan": dict(plan),
            "locked_result_sha256": locked.sha256,
            "approved_explanation_view": explanation_view,
            "metric_definitions": metric_definitions,
            "formula_definitions": formula_definitions,
        }
        return f"""You are the explanation stage of a governed EA what-if application.

Explain only the supplied lens and metrics in plain business language. Treat the
locked result as immutable. Do not recalculate, replace, infer, or introduce any
number. Use only the supplied presentation values, including their evidence labels.
Clearly separate committed target-term value from annualized value. State that an
unavailable behavioral result is unavailable. Include assumptions, limitations, data
quality concerns, and formula meaning. Do not summarize values from any other customer
policy. Do not abbreviate amounts into thousands, millions, or billions. Do not add
counts of metrics or numbered headings. Explain Monte Carlo results as assumption-based
uncertainty, not as historical or ML prediction. Do not include implementation details
or SQL.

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
        try:
            self.numeric_guard.validate(explanation, locked)
        except ExplanationError as exc:
            raise ExplanationRejected(
                str(exc), explanation=explanation, raw_response=response
            ) from exc
        if not locked.verify():
            raise ExplanationError("Locked result changed during explanation")
        return explanation, response
