"""JSON contracts shared by the planning and result stages."""

PLAN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status"],
    "properties": {
        "status": {"enum": ["supported", "unsupported", "needs_clarification"]},
        "scenario_capability_id": {"type": "string"},
        "lens": {"type": "string"},
        "metrics": {
            "type": "array",
            "items": {"type": "string"},
            "uniqueItems": True,
        },
        "levers": {"type": "object"},
        "filters": {"type": "object"},
        "formula_ids": {
            "type": "array",
            "items": {"type": "string"},
            "uniqueItems": True,
        },
        "customer_policy": {"type": "string"},
        "clarifications": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string"},
    },
    "allOf": [
        {
            "if": {"properties": {"status": {"const": "supported"}}},
            "then": {
                "required": [
                    "scenario_capability_id",
                    "lens",
                    "metrics",
                    "levers",
                    "filters",
                    "formula_ids",
                    "clarifications",
                ]
            },
        }
    ],
}


REGISTRY_ENVELOPE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["registry_type", "registry_version", "items"],
    "properties": {
        "registry_type": {"type": "string"},
        "registry_version": {"type": "integer", "minimum": 1},
        "items": {"type": "array", "items": {"type": "object"}},
    },
}


REGISTRY_REQUIRED_FIELDS = {
    "metrics": {
        "id",
        "version",
        "label",
        "definition",
        "unit",
        "required_aggregates",
        "evidence_type",
        "approval_status",
    },
    "levers": {
        "id",
        "version",
        "label",
        "data_type",
        "unit",
        "minimum",
        "maximum",
        "supported_lenses",
        "approval_status",
    },
    "filters": {
        "id",
        "column",
        "data_type",
        "operators",
        "required",
        "approval_status",
    },
    "formulas": {
        "id",
        "version",
        "description",
        "applies_to",
        "required_inputs",
        "expression",
        "output_unit",
        "zero_division",
        "evidence_type",
        "approval_status",
        "deprecated",
    },
    "capabilities": {
        "id",
        "version",
        "lens",
        "lever",
        "supported_metrics",
        "allowed_formula_ids",
        "required_formula_ids",
        "formula_roles",
        "annualization_months",
        "query_id",
        "customer_policies",
        "default_customer_policy",
        "approval_status",
    },
    "queries": {
        "id",
        "version",
        "baseline_sql",
        "quality_sql",
        "read_only",
        "approval_status",
    },
    "assumptions": {
        "id",
        "version",
        "description",
        "capability_id",
        "metric_id",
        "parameter",
        "formula_role",
        "default_case_id",
        "cases",
        "evidence_type",
        "owner",
        "approval_status",
    },
    "simulations": {
        "id",
        "version",
        "description",
        "capability_id",
        "metric_id",
        "assumption_profile_id",
        "distribution",
        "iterations",
        "random_seed",
        "histogram_bins",
        "evidence_type",
        "historically_validated",
        "owner",
        "approval_status",
    },
}


EVIDENCE_TYPES = {
    "observed",
    "calculated",
    "assumption_based",
    "predicted",
    "statistical_extrapolation",
    "qualitative",
    "unavailable",
}
