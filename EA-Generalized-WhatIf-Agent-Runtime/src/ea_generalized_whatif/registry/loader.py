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
        }

    @property
    def fingerprint(self) -> str:
        canonical = json.dumps(self._raw, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
