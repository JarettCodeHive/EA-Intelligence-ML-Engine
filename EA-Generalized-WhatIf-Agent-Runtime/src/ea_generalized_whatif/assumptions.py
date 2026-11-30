"""Resolve explicit or registry-approved fallback assumptions."""

from __future__ import annotations

from typing import Any, Mapping

from .registry import RegistryStore


class AssumptionResolver:
    def __init__(self, registries: RegistryStore):
        self.registries = registries

    def resolve(
        self,
        plan: Mapping[str, Any],
        explicit: Mapping[str, Any] | None,
        *,
        use_registry_default: bool,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        explicit_values = dict(explicit or {})
        if explicit_values:
            return explicit_values, {
                "source": "user_supplied",
                "profile_id": None,
                "selected_case_id": None,
                "historically_validated": False,
                "user_confirmed": True,
                "cases": [],
            }
        if not use_registry_default:
            return {}, {
                "source": "none",
                "profile_id": None,
                "selected_case_id": None,
                "historically_validated": False,
                "user_confirmed": False,
                "cases": [],
            }
        profile = self.registries.assumption_profile_for(
            plan["scenario_capability_id"]
        )
        if profile is None:
            return {}, {
                "source": "none",
                "profile_id": None,
                "selected_case_id": None,
                "historically_validated": False,
                "user_confirmed": False,
                "cases": [],
            }
        selected = next(
            case
            for case in profile["cases"]
            if case["id"] == profile["default_case_id"]
        )
        values = {profile["parameter"]: float(selected["value"])}
        context = {
            "source": "registry_default",
            "profile_id": profile["id"],
            "profile_version": profile["version"],
            "description": profile["description"],
            "selected_case_id": selected["id"],
            "selected_case_label": selected["label"],
            "historically_validated": False,
            "user_confirmed": False,
            "approval_status": profile["approval_status"],
            "production_ratification_required": profile.get(
                "production_ratification_required", False
            ),
            "parameter": profile["parameter"],
            "formula_role": profile["formula_role"],
            "cases": [dict(case) for case in profile["cases"]],
        }
        return values, context
