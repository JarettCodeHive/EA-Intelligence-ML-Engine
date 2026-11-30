"""Ask the existing Cortex Agent to map a question to registered capabilities."""

from __future__ import annotations

import json
import re
from typing import Any, Mapping

from ..agent_client import CortexAgentClient, extract_text
from ..errors import PlanningError
from ..registry import RegistryStore


def parse_json_object(text: str) -> dict[str, Any]:
    candidate = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", candidate, re.DOTALL)
    if fenced:
        candidate = fenced.group(1)
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            raise PlanningError("Agent response does not contain a JSON object")
        try:
            value = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as exc:
            raise PlanningError(f"Agent returned invalid planning JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise PlanningError("Agent planning response must be a JSON object")
    return value


class AgentPlanner:
    def __init__(self, agent: CortexAgentClient, registries: RegistryStore):
        self.agent = agent
        self.registries = registries

    def build_prompt(
        self, question: str, assumptions: Mapping[str, Any] | None = None
    ) -> str:
        catalog = json.dumps(self.registries.planning_catalog(), indent=2)
        assumptions_json = json.dumps(dict(assumptions or {}), indent=2)
        return f"""You are the governed planning stage for an EA what-if application.

Map the user question only to the supplied registry catalogue. Return exactly one JSON
object and no prose or Markdown. Never create SQL, formulas, IDs, filters, metrics,
levers, values, or assumptions that are not supplied by the user or catalogue.

For a supported plan return these fields:
- status: "supported"
- scenario_capability_id
- lens
- metrics
- levers, using baseline_months and target_months for duration changes
- filters
- formula_ids
- customer_policy
- clarifications: []

The levers field MUST be an object keyed by lever ID, not an array. Use this exact
shape for a duration change:
"levers": {{
  "minimum_contract_duration": {{
    "baseline_months": 36,
    "target_months": 24
  }}
}}

The filters field MUST be an object. Use "filters": {{}} when no filters were supplied.

Include the formula assigned to the percentage_adjustment role only when an explicit
percentage assumption is provided. If information required to identify the source or target duration is missing,
return status "needs_clarification" and list concise questions. If no capability matches,
return status "unsupported" and a reason.

REGISTRY CATALOGUE:
{catalog}

EXPLICIT APPLICATION ASSUMPTIONS:
{assumptions_json}

USER QUESTION:
{question}
"""

    def plan(
        self,
        connection: Any,
        question: str,
        assumptions: Mapping[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        response = self.agent.run_sql(
            connection, self.build_prompt(question, assumptions)
        )
        text = extract_text(response)
        if not text:
            raise PlanningError("Agent planning response contains no text")
        return parse_json_object(text), response
