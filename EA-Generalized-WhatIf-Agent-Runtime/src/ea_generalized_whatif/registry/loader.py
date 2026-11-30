"""Load and cross-validate version-controlled JSON registries."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import ValidationError, validate

from ..config import validate_identifier
from ..contracts import (
    EVIDENCE_TYPES,
    REGISTRY_ENVELOPE_SCHEMA,
    REGISTRY_REQUIRED_FIELDS,
)
from ..errors import ConfigurationError


REGISTRY_FILES = {
    "metrics": "metrics.json",
    "levers": "levers.json",
    "filters": "filters.json",
    "formulas": "formulas.json",
    "capabilities": "capabilities.json",
    "queries": "queries.json",
    "assumptions": "assumptions.json",
    "simulations": "simulations.json",
}


class RegistryStore:
    def __init__(self, directory: Path):
        self.directory = directory.resolve()
        self._registries: dict[str, dict[str, dict[str, Any]]] = {}
        self._raw: dict[str, dict[str, Any]] = {}
        self._load()
        self._cross_validate()

    def _load(self) -> None:
        for registry_type, filename in REGISTRY_FILES.items():
            path = self.directory / filename
            if not path.is_file():
                raise ConfigurationError(f"Missing {registry_type} registry: {path}")
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                validate(payload, REGISTRY_ENVELOPE_SCHEMA)
            except (json.JSONDecodeError, ValidationError) as exc:
                raise ConfigurationError(f"Invalid registry {path}: {exc}") from exc
            if payload["registry_type"] != registry_type:
                raise ConfigurationError(
                    f"Registry {path} declares {payload['registry_type']!r}, "
                    f"expected {registry_type!r}"
                )
            required = REGISTRY_REQUIRED_FIELDS[registry_type]
            indexed: dict[str, dict[str, Any]] = {}
            for position, item in enumerate(payload["items"]):
                missing = sorted(required - set(item))
                if missing:
                    raise ConfigurationError(
                        f"{path} item {position} is missing: {', '.join(missing)}"
                    )
                item_id = item["id"]
                if not isinstance(item_id, str) or not item_id:
                    raise ConfigurationError(f"{path} item {position} has invalid id")
                if item_id in indexed:
                    raise ConfigurationError(f"Duplicate {registry_type} id: {item_id}")
                indexed[item_id] = item
            self._raw[registry_type] = payload
            self._registries[registry_type] = indexed

    def _cross_validate(self) -> None:
        for item in self.all("filters"):
            validate_identifier(item["column"])
            if item["operators"] != ["eq"]:
                raise ConfigurationError(
                    f"Filter {item['id']} currently supports only the eq operator"
                )
        for item in self.all("metrics"):
            if item["evidence_type"] not in EVIDENCE_TYPES:
                raise ConfigurationError(
                    f"Metric {item['id']} has invalid evidence type"
                )
        for item in self.all("formulas"):
            if item["evidence_type"] not in EVIDENCE_TYPES:
                raise ConfigurationError(
                    f"Formula {item['id']} has invalid evidence type"
                )
            if item["deprecated"] or item["approval_status"] not in {
                "approved",
                "provisional",
            }:
                raise ConfigurationError(f"Formula {item['id']} is not enabled")
            applies = item["applies_to"]
            self.get("levers", applies["lever"])
            for metric_id in applies["metrics"]:
                self.get("metrics", metric_id)
        for item in self.all("capabilities"):
            self.get("levers", item["lever"])
            self.get("queries", item["query_id"])
            for metric_id in item["supported_metrics"]:
                self.get("metrics", metric_id)
            for formula_id in item["allowed_formula_ids"]:
                formula = self.get("formulas", formula_id)
                applies = formula["applies_to"]
                if applies["lens"] != item["lens"] or applies["lever"] != item["lever"]:
                    raise ConfigurationError(
                        f"Formula {formula_id} is incompatible with capability {item['id']}"
                    )
                if not set(applies["metrics"]).issubset(item["supported_metrics"]):
                    raise ConfigurationError(
                        f"Formula {formula_id} references metrics outside capability {item['id']}"
                    )
            if not set(item["required_formula_ids"]).issubset(
                item["allowed_formula_ids"]
            ):
                raise ConfigurationError(
                    f"Capability {item['id']} requires a formula it does not allow"
                )
            if not set(item["formula_roles"].values()).issubset(
                item["allowed_formula_ids"]
            ):
                raise ConfigurationError(
                    f"Capability {item['id']} maps a formula role outside its allowlist"
                )
            if item["default_customer_policy"] not in item["customer_policies"]:
                raise ConfigurationError(
                    f"Capability {item['id']} has invalid default customer policy"
                )
        for item in self.all("queries"):
            if item["read_only"] is not True:
                raise ConfigurationError(f"Query {item['id']} is not declared read-only")
        for item in self.all("assumptions"):
            capability = self.get("capabilities", item["capability_id"])
            self.get("metrics", item["metric_id"])
            if item["metric_id"] not in capability["supported_metrics"]:
                raise ConfigurationError(
                    f"Assumption profile {item['id']} targets an unsupported metric"
                )
            if item["formula_role"] not in capability["formula_roles"]:
                raise ConfigurationError(
                    f"Assumption profile {item['id']} has an unknown formula role"
                )
            if item["evidence_type"] != "assumption_based":
                raise ConfigurationError(
                    f"Assumption profile {item['id']} must be assumption_based"
                )
            case_ids = [case.get("id") for case in item["cases"]]
            if len(case_ids) != len(set(case_ids)) or not all(case_ids):
                raise ConfigurationError(
                    f"Assumption profile {item['id']} has invalid case IDs"
                )
            if item["default_case_id"] not in case_ids:
                raise ConfigurationError(
                    f"Assumption profile {item['id']} has an invalid default case"
                )
            for case in item["cases"]:
                if set(case) != {"id", "label", "value"}:
                    raise ConfigurationError(
                        f"Assumption profile {item['id']} has an invalid case"
                    )
                value = case["value"]
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ConfigurationError(
                        f"Assumption profile {item['id']} has a non-numeric value"
                    )
                if value < -100 or value > 1000:
                    raise ConfigurationError(
                        f"Assumption profile {item['id']} value is out of range"
                    )
        for item in self.all("simulations"):
            capability = self.get("capabilities", item["capability_id"])
            self.get("metrics", item["metric_id"])
            assumption_profile = self.get(
                "assumptions", item["assumption_profile_id"]
            )
            if item["metric_id"] not in capability["supported_metrics"]:
                raise ConfigurationError(
                    f"Simulation {item['id']} targets an unsupported metric"
                )
            if assumption_profile["capability_id"] != item["capability_id"]:
                raise ConfigurationError(
                    f"Simulation {item['id']} and assumption profile capabilities differ"
                )
            distribution = item["distribution"]
            required_distribution_fields = {
                "type",
                "minimum_change_pct",
                "most_likely_change_pct",
                "maximum_change_pct",
            }
            if set(distribution) != required_distribution_fields:
                raise ConfigurationError(
                    f"Simulation {item['id']} has invalid distribution fields"
                )
            if distribution["type"] != "triangular":
                raise ConfigurationError(
                    f"Simulation {item['id']} has unsupported distribution type"
                )
            minimum = distribution["minimum_change_pct"]
            mode = distribution["most_likely_change_pct"]
            maximum = distribution["maximum_change_pct"]
            if not all(
                isinstance(value, (int, float)) and not isinstance(value, bool)
                for value in (minimum, mode, maximum)
            ) or not minimum <= mode <= maximum:
                raise ConfigurationError(
                    f"Simulation {item['id']} has invalid triangular parameters"
                )
            case_values = [case["value"] for case in assumption_profile["cases"]]
            default_value = next(
                case["value"]
                for case in assumption_profile["cases"]
                if case["id"] == assumption_profile["default_case_id"]
            )
            if minimum != min(case_values) or maximum != max(case_values) or mode != default_value:
                raise ConfigurationError(
                    f"Simulation {item['id']} is inconsistent with its assumption profile"
                )
            if not 100 <= item["iterations"] <= 1000000:
                raise ConfigurationError(
                    f"Simulation {item['id']} iterations are outside 100..1000000"
                )
            if not 5 <= item["histogram_bins"] <= 100:
                raise ConfigurationError(
                    f"Simulation {item['id']} histogram bins are outside 5..100"
                )
            if item["evidence_type"] != "assumption_based":
                raise ConfigurationError(
                    f"Simulation {item['id']} must be assumption_based"
                )

    def get(self, registry_type: str, item_id: str) -> dict[str, Any]:
        try:
            return self._registries[registry_type][item_id]
        except KeyError as exc:
            raise ConfigurationError(
                f"Unknown {registry_type} registry ID: {item_id!r}"
            ) from exc

    def all(self, registry_type: str) -> list[dict[str, Any]]:
        try:
            return list(self._registries[registry_type].values())
        except KeyError as exc:
            raise ConfigurationError(f"Unknown registry type: {registry_type}") from exc

    def planning_catalog(self) -> dict[str, Any]:
        return {
            "capabilities": [
                {
                    "id": item["id"],
                    "description": item.get("description", ""),
                    "lens": item["lens"],
                    "lever": item["lever"],
                    "supported_metrics": item["supported_metrics"],
                    "allowed_formula_ids": item["allowed_formula_ids"],
                    "required_formula_ids": item["required_formula_ids"],
                    "formula_roles": item["formula_roles"],
                    "customer_policies": item["customer_policies"],
                    "default_customer_policy": item["default_customer_policy"],
                }
                for item in self.all("capabilities")
            ],
            "levers": self.all("levers"),
            "filters": [
                {
                    "id": item["id"],
                    "data_type": item["data_type"],
                    "operators": item["operators"],
                }
                for item in self.all("filters")
            ],
            "formulas": [
                {
                    "id": item["id"],
                    "description": item["description"],
                    "required_inputs": item["required_inputs"],
                    "evidence_type": item["evidence_type"],
                }
                for item in self.all("formulas")
            ],
            "assumption_profiles": [
                {
                    "id": item["id"],
                    "description": item["description"],
                    "capability_id": item["capability_id"],
                    "metric_id": item["metric_id"],
                    "default_case_id": item["default_case_id"],
                    "case_ids": [case["id"] for case in item["cases"]],
                    "evidence_type": item["evidence_type"],
                }
                for item in self.all("assumptions")
            ],
            "simulation_profiles": [
                {
                    "id": item["id"],
                    "description": item["description"],
                    "capability_id": item["capability_id"],
                    "metric_id": item["metric_id"],
                    "distribution_type": item["distribution"]["type"],
                    "evidence_type": item["evidence_type"],
                }
                for item in self.all("simulations")
            ],
        }

    def assumption_profile_for(self, capability_id: str) -> dict[str, Any] | None:
        matches = [
            item
            for item in self.all("assumptions")
            if item["capability_id"] == capability_id
            and item["approval_status"] == "approved"
        ]
        if len(matches) > 1:
            raise ConfigurationError(
                f"Multiple approved default assumption profiles for {capability_id}"
            )
        return matches[0] if matches else None

    def simulation_profile_for(self, capability_id: str) -> dict[str, Any] | None:
        matches = [
            item
            for item in self.all("simulations")
            if item["capability_id"] == capability_id
            and item["approval_status"] == "approved"
        ]
        if len(matches) > 1:
            raise ConfigurationError(
                f"Multiple approved simulation profiles for {capability_id}"
            )
        return matches[0] if matches else None

    @property
    def fingerprint(self) -> str:
        canonical = json.dumps(self._raw, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
