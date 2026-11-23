"""CIRCUIT API adapter for grounded explanations of scenario results.

The numerical scenario remains owned by ``scenario_engine.py``.  This module
only sends a small, aggregate result payload to CIRCUIT and normalizes the
generated explanation returned by the service.

The final CIRCUIT endpoint contract is still to be confirmed.  Keep contract-
specific changes inside ``prepare_request`` and ``normalize_response`` rather
than spreading them through the Streamlit application.
"""

from __future__ import annotations

import hashlib
import json
import math
import numbers
from typing import Any, Mapping, Optional

import requests

import config as C


LENS_IDS = (
    "growth",
    "discounting",
    "customer_value",
    "ops_cost_and_simplicity",
)

LENS_ALIASES = {
    "growth": "growth",
    "discounting": "discounting",
    "discount": "discounting",
    "customer_value": "customer_value",
    "customer value": "customer_value",
    "ops_cost_and_simplicity": "ops_cost_and_simplicity",
    "ops cost & simplicity": "ops_cost_and_simplicity",
    "ops cost and simplicity": "ops_cost_and_simplicity",
}


class CircuitError(RuntimeError):
    """Base exception for CIRCUIT configuration, transport and response errors."""


class CircuitConfigurationError(CircuitError):
    """Raised when the CIRCUIT client is missing required configuration."""


class CircuitResponseError(CircuitError):
    """Raised when CIRCUIT returns an unsuccessful or unusable response."""


def _json_safe(value: Any) -> Any:
    """Convert pandas/numpy-like scalars and nested values to JSON-safe values."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    return str(value)


def build_scenario_payload(prompt: str, result: Mapping[str, Any]) -> dict:
    """Build the aggregate, non-row-level context sent to CIRCUIT."""
    active_levers = {
        key: value
        for key, value in result.get("levers", {}).items()
        if value is not None and abs(float(value)) > 1e-9
    }

    metrics = []
    for metric in result.get("metrics", []):
        metrics.append(
            {
                "name": metric.get("metric"),
                "format": metric.get("format"),
                "baseline": metric.get("baseline"),
                "scenario": metric.get("scenario"),
                "absolute_impact": metric.get("absolute_impact"),
                "percentage_impact": metric.get("pct_impact"),
            }
        )

    attribution = []
    for item in result.get("attribution", []):
        attribution.append(
            {
                "lever": item.get("lever"),
                "tcv_impact": item.get("delta_tcv"),
                "resolution": item.get("resolution"),
                "calculation_detail": item.get("detail"),
            }
        )

    payload = {
        "task": "explain_ea_what_if_scenario",
        "scenario": {
            "question": (prompt or "").strip(),
            "fiscal_quarter_id": result.get("fiscal_quarter_id"),
            "quarter_label": result.get("quarter_label"),
            "active_levers": active_levers,
        },
        "metrics": metrics,
        "attribution": attribution,
        "diagnostics": result.get("diagnostics", {}),
        "warnings": result.get("warnings", []),
        "model_status": result.get("model_status", {}),
        "required_lenses": list(LENS_IDS),
        "instructions": [
            "Treat all supplied numerical values as immutable facts.",
            "Do not recalculate, modify, or invent numerical values.",
            "Use approved Cisco guidance only for business context and interpretation.",
            "Distinguish model-driven, measured-base, direct, and unavailable results.",
            "Do not present predictive association as validated causation.",
            "For Ops Cost & Simplicity, report the numeric result as unavailable unless supplied.",
            "Return assumptions, limitations, and supporting references.",
        ],
    }
    return _json_safe(payload)


def payload_fingerprint(payload: Mapping[str, Any]) -> str:
    """Stable ID used to prevent showing an explanation for changed controls."""
    encoded = json.dumps(
        _json_safe(payload), sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _parse_json_object(raw: str, label: str) -> dict:
    if not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CircuitConfigurationError(
            "{} must contain a valid JSON object: {}".format(label, exc)
        ) from exc
    if not isinstance(value, dict):
        raise CircuitConfigurationError("{} must be a JSON object".format(label))
    return value


def _string_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        for key in (
            "explanation", "answer", "response", "output", "content", "text", "message"
        ):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    return ""


def _normalize_references(value: Any) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        value = [value]
    references = []
    for index, item in enumerate(value, start=1):
        if isinstance(item, str):
            references.append({"id": item, "title": item})
            continue
        if not isinstance(item, Mapping):
            continue
        references.append(
            {
                "id": item.get("id")
                or item.get("citation_id")
                or item.get("document_id")
                or "reference-{}".format(index),
                "title": item.get("title")
                or item.get("document")
                or item.get("name")
                or "Reference {}".format(index),
                "document_id": item.get("document_id"),
                "version": item.get("version"),
                "effective_date": item.get("effective_date"),
                "page": item.get("page") or item.get("section"),
                "url": item.get("url") or item.get("source_url") or item.get("link"),
            }
        )
    return references


def _response_root(data: Mapping[str, Any]) -> Mapping[str, Any]:
    """Find a likely generated-answer object in common API wrapper shapes."""
    if any(
        key in data
        for key in ("summary", "lenses", "answer", "content", "text", "message")
    ):
        return data
    for key in ("result", "response", "data", "output"):
        nested = data.get(key)
        if isinstance(nested, Mapping):
            return nested
    return data


def normalize_response(data: Mapping[str, Any]) -> dict:
    """Normalize structured or text CIRCUIT answers for the Streamlit UI."""
    if not isinstance(data, Mapping):
        raise CircuitResponseError("CIRCUIT response must be a JSON object")

    root = _response_root(data)
    summary = ""
    for key in (
        "summary", "answer", "response", "output", "content", "text", "message"
    ):
        summary = _string_value(root.get(key))
        if summary:
            break

    raw_lenses = root.get("lenses", {})
    lenses = {}
    if isinstance(raw_lenses, Mapping):
        for raw_key, raw_value in raw_lenses.items():
            normalized_key = LENS_ALIASES.get(str(raw_key).strip().lower())
            if not normalized_key:
                continue
            if isinstance(raw_value, str):
                lenses[normalized_key] = {
                    "status": "available",
                    "explanation": raw_value,
                    "references": [],
                }
            elif isinstance(raw_value, Mapping):
                lenses[normalized_key] = {
                    "status": raw_value.get("status", "available"),
                    "explanation": _string_value(raw_value),
                    "references": raw_value.get("references")
                    or raw_value.get("citations")
                    or raw_value.get("sources")
                    or [],
                }

    references = _normalize_references(
        root.get("references")
        or root.get("citations")
        or root.get("sources")
        or data.get("references")
        or data.get("citations")
    )

    assumptions = root.get("assumptions", [])
    limitations = root.get("limitations", [])
    if isinstance(assumptions, str):
        assumptions = [assumptions]
    if isinstance(limitations, str):
        limitations = [limitations]

    # Some chat APIs use an OpenAI-compatible choices envelope.
    if not summary and isinstance(data.get("choices"), list) and data["choices"]:
        first = data["choices"][0]
        if isinstance(first, Mapping):
            summary = _string_value(first.get("message") or first.get("text"))

    if not summary and not lenses:
        raise CircuitResponseError(
            "CIRCUIT returned JSON, but no generated answer or lens explanations "
            "were recognized. Update normalize_response() for the confirmed API schema."
        )

    return {
        "summary": summary,
        "lenses": lenses,
        "assumptions": _json_safe(assumptions),
        "limitations": _json_safe(limitations),
        "references": references,
        "request_id": data.get("request_id") or data.get("id"),
        "raw_response": _json_safe(data),
    }


class CircuitClient:
    """Thin HTTP client shared by Streamlit and the connection test script."""

    def __init__(
        self,
        settings: Optional[Mapping[str, Any]] = None,
        session: Optional[requests.Session] = None,
    ):
        self.settings = dict(settings or C.CIRCUIT)
        self.session = session or requests.Session()

    @property
    def is_configured(self) -> bool:
        return bool(str(self.settings.get("api_url", "")).strip())

    def _timeout(self) -> float:
        try:
            return float(self.settings.get("timeout_seconds", 30))
        except (TypeError, ValueError) as exc:
            raise CircuitConfigurationError(
                "CIRCUIT_TIMEOUT_SECONDS must be numeric"
            ) from exc

    def _verify_ssl(self) -> bool:
        return str(self.settings.get("verify_ssl", "true")).lower() not in {
            "0", "false", "no", "off"
        }

    def _headers(self) -> dict:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        token = str(self.settings.get("api_token", "")).strip()
        if token:
            header = str(self.settings.get("auth_header", "Authorization")).strip()
            scheme = str(self.settings.get("auth_scheme", "Bearer")).strip()
            headers[header] = "{} {}".format(scheme, token).strip()

        api_key = str(self.settings.get("api_key", "")).strip()
        if api_key:
            headers[str(self.settings.get("api_key_header", "X-API-Key"))] = api_key

        headers.update(
            _parse_json_object(
                str(self.settings.get("extra_headers_json", "")),
                "CIRCUIT_EXTRA_HEADERS_JSON",
            )
        )
        return headers

    def prepare_request(self, scenario_payload: Mapping[str, Any]) -> dict:
        """Build the provisional API body; adapt here when Cisco confirms it."""
        body = {
            "query": (
                "Explain the supplied EA What-If numerical result under Growth, "
                "Discounting, Customer Value, and Ops Cost & Simplicity. Use "
                "approved Cisco guidance, preserve every supplied number, state "
                "assumptions and limitations, and return supporting references."
            ),
            "scenario_context": _json_safe(scenario_payload),
            "requested_response": {
                "format": "json",
                "fields": [
                    "summary", "lenses", "assumptions", "limitations", "references"
                ],
            },
        }
        data_source = str(self.settings.get("data_source", "")).strip()
        if data_source:
            body["data_source"] = data_source
        filters = _parse_json_object(
            str(self.settings.get("metadata_filter_json", "")),
            "CIRCUIT_METADATA_FILTER_JSON",
        )
        if filters:
            body["metadata_filter"] = filters
        return body

    def explain(self, scenario_payload: Mapping[str, Any]) -> dict:
        if not self.is_configured:
            raise CircuitConfigurationError(
                "CIRCUIT_API_URL is not configured. See .env.example and "
                "docs/09_CIRCUIT_API_INTEGRATION.md."
            )

        url = str(self.settings["api_url"]).strip()
        try:
            response = self.session.post(
                url,
                headers=self._headers(),
                json=self.prepare_request(scenario_payload),
                timeout=self._timeout(),
                verify=self._verify_ssl(),
            )
        except requests.RequestException as exc:
            raise CircuitError("CIRCUIT request failed: {}".format(exc)) from exc

        if not response.ok:
            detail = (response.text or "").strip().replace("\n", " ")[:500]
            raise CircuitResponseError(
                "CIRCUIT returned HTTP {}: {}".format(response.status_code, detail)
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise CircuitResponseError(
                "CIRCUIT returned a non-JSON response"
            ) from exc
        return normalize_response(data)

