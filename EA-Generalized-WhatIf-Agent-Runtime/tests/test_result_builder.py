import copy

import pytest

from ea_generalized_whatif.calculation import FormulaEngine, ResultBuilder


def builder(registries):
    return ResultBuilder(registries, FormulaEngine(registries))


def test_one_year_result_is_registry_driven(
    registries, plan_12, aggregate_data
):
    locked = builder(registries).build(
        "three years to one year", plan_12, aggregate_data
    )
    result = locked.payload
    customer_size = result["metrics"]["customer_size"]
    assert customer_size["baseline"]["value"] == pytest.approx(3000)
    assert customer_size["scenario"]["value"] == pytest.approx(1000)
    assert customer_size["delta"]["direction"] == "decrease"
    assert customer_size["delta"]["absolute_magnitude"] == pytest.approx(2000)
    assert customer_size["delta"]["percent_magnitude"] == pytest.approx(
        66.6666666667
    )
    assert customer_size["presentation"]["change"] == "decrease $2,000.00 (66.67%)"
    assert customer_size["annualized_comparison"]["baseline"] == pytest.approx(1000)
    assert customer_size["annualized_comparison"]["scenario"] == pytest.approx(1000)
    assert result["metrics"]["number_of_customers"]["scenario"]["evidence"] == "unavailable"
    assert result["status"] == "partial"
    assert result["unavailable_scenario_metrics"] == ["number_of_customers"]
    assert locked.verify()


def test_two_year_result_needs_no_formula_code_change(
    registries, plan_24, aggregate_data
):
    locked = builder(registries).build(
        "three years to two years", plan_24, aggregate_data
    )
    customer_size = locked.payload["metrics"]["customer_size"]
    assert customer_size["scenario"]["value"] == pytest.approx(2000)
    assert customer_size["annualized_comparison"]["scenario"] == pytest.approx(1000)


def test_explicit_assumption_is_labeled(registries, plan_12, aggregate_data):
    plan = copy.deepcopy(plan_12)
    plan["formula_ids"].append("percentage_adjustment_v1")
    locked = builder(registries).build(
        "assume customer growth",
        plan,
        aggregate_data,
        {"customer_count_change_pct": 5},
    )
    count = locked.payload["metrics"]["number_of_customers"]
    assert count["scenario"]["value"] == pytest.approx(105)
    assert count["scenario"]["evidence"] == "assumption_based"


def test_lock_detects_payload_tampering(registries, plan_12, aggregate_data):
    locked = builder(registries).build("question", plan_12, aggregate_data)
    locked.payload["metrics"]["customer_size"]["scenario"]["value"] = 999999
    assert not locked.verify()
