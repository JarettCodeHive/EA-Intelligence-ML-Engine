import copy

import pytest

from ea_generalized_whatif.errors import PlanningError
from ea_generalized_whatif.planning import PlanValidator


def test_one_and_two_year_plans_use_same_validator(registries, plan_12, plan_24):
    validator = PlanValidator(registries)
    assert (
        validator.validate(plan_12)["levers"]["minimum_contract_duration"][
            "target_months"
        ]
        == 12
    )
    assert (
        validator.validate(plan_24)["levers"]["minimum_contract_duration"][
            "target_months"
        ]
        == 24
    )


def test_agent_lever_list_is_normalized_to_governed_object(registries, plan_24):
    plan = copy.deepcopy(plan_24)
    plan["levers"] = [
        {
            "id": "minimum_contract_duration",
            "baseline_months": 36,
            "target_months": 24,
        }
    ]
    plan["filters"] = []
    validated = PlanValidator(registries).validate(plan)
    assert validated["levers"] == {
        "minimum_contract_duration": {
            "baseline_months": 36.0,
            "target_months": 24.0,
        }
    }
    assert validated["filters"] == {}


def test_agent_lever_list_with_extra_fields_is_rejected(registries, plan_24):
    plan = copy.deepcopy(plan_24)
    plan["levers"] = [
        {
            "id": "minimum_contract_duration",
            "baseline_months": 36,
            "target_months": 24,
            "sql": "DROP TABLE important_data",
        }
    ]
    with pytest.raises(PlanningError):
        PlanValidator(registries).validate(plan)


def test_unknown_formula_is_rejected(registries, plan_12):
    plan = copy.deepcopy(plan_12)
    plan["formula_ids"].append("agent_invented_formula")
    with pytest.raises(PlanningError):
        PlanValidator(registries).validate(plan)


def test_out_of_range_duration_is_rejected(registries, plan_12):
    plan = copy.deepcopy(plan_12)
    plan["levers"]["minimum_contract_duration"]["target_months"] = 1000
    with pytest.raises(PlanningError):
        PlanValidator(registries).validate(plan)


def test_assumption_requires_registered_percentage_formula(registries, plan_12):
    with pytest.raises(PlanningError):
        PlanValidator(registries).validate(
            plan_12, {"customer_count_change_pct": 5}
        )


def test_percentage_formula_requires_explicit_assumption(registries, plan_12):
    plan = copy.deepcopy(plan_12)
    plan["formula_ids"].append("percentage_adjustment_v1")
    with pytest.raises(PlanningError):
        PlanValidator(registries).validate(plan)
