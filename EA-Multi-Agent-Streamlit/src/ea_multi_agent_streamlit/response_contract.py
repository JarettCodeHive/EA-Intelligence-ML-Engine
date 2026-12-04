"""Structured Agent-response contract used by the editable UI sections."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EditableParameterSpec:
    key: str
    label: str
    unit: str


@dataclass(frozen=True)
class ParsedAgentResponse:
    analysis_markdown: str
    parameter_values: dict[str, str]
    is_structured: bool = False


AGENT_PARAMETER_SPECS: dict[str, tuple[EditableParameterSpec, ...]] = {
    "growth": (
        EditableParameterSpec("number_of_customers", "Number of customers", "customers"),
        EditableParameterSpec("customer_size", "Customer size", "USD per customer"),
        EditableParameterSpec("term", "Term", "years or months"),
        EditableParameterSpec("renewal_rate", "Renewal rate", "percentage"),
        EditableParameterSpec("tcv_10_year", "TCV for a 10-year period", "USD"),
    ),
    "ops_cost": (
        EditableParameterSpec("percentage_of_tcv", "Percentage of TCV", "percentage"),
        EditableParameterSpec("number_of_cases", "Number of cases", "cases"),
        EditableParameterSpec("people_count", "People count", "people"),
    ),
}


_JSON_FENCE = re.compile(r"```json\s*(\{.*?\})\s*```", re.IGNORECASE | re.DOTALL)


def _json_object(response_text: str) -> dict[str, Any] | None:
    """Return a JSON object from a full JSON response or a fenced JSON block."""

    candidates = [response_text.strip()]
    match = _JSON_FENCE.search(response_text)
    if match:
        candidates.insert(0, match.group(1))

    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(payload, dict):
            return payload
    return None


def _display_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return str(value)
    return ""


def parse_agent_response(agent_key: str, response_text: str | None) -> ParsedAgentResponse:
    """Parse the optional structured contract without breaking Markdown responses."""

    original = response_text or ""
    specs = AGENT_PARAMETER_SPECS.get(agent_key, ())
    blank_values = {spec.key: "" for spec in specs}
    payload = _json_object(original)
    if payload is None:
        return ParsedAgentResponse(original, blank_values)

    raw_parameters = payload.get("user_editable_parameters")
    if not isinstance(raw_parameters, dict):
        return ParsedAgentResponse(original, blank_values)

    values = dict(blank_values)
    for spec in specs:
        raw_value = raw_parameters.get(spec.key)
        if isinstance(raw_value, dict):
            raw_value = raw_value.get("value")
        values[spec.key] = _display_value(raw_value)

    analysis = payload.get("analysis_markdown")
    if not isinstance(analysis, str) or not analysis.strip():
        analysis = original

    return ParsedAgentResponse(analysis.strip(), values, is_structured=True)


def build_reanalysis_prompt(
    original_question: str,
    agent_key: str,
    parameter_values: dict[str, str],
) -> str:
    """Build an explicit override request for one Agent section."""

    specs = AGENT_PARAMETER_SPECS.get(agent_key, ())
    selected: list[str] = []
    for spec in specs:
        value = parameter_values.get(spec.key, "").strip()
        if value:
            selected.append(f"- {spec.label}: {value} ({spec.unit})")

    overrides = "\n".join(selected) or "- No values were supplied."
    recognized_keys = ", ".join(spec.key for spec in specs)
    return f"""Re-run the analysis for this Agent only.

Original business question:
{original_question.strip()}

User-edited parameter overrides:
{overrides}

Treat the supplied values as explicit user overrides. Recalculate every applicable
final output using these values together with unchanged values from the original
analysis. Clearly identify the overrides, calculations, assumptions, unavailable
information, and resulting impact. Do not invent values for blank parameters.

Return one valid JSON object with no text outside it. Use these exact parameter
keys under user_editable_parameters: {recognized_keys}. Each parameter must contain
value, unit, and source. Use null when unavailable. Put the complete business-facing
response in analysis_markdown using Markdown.
"""
