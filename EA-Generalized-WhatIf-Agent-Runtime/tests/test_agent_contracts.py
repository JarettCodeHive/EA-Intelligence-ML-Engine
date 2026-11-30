import pytest

from ea_generalized_whatif.calculation import FormulaEngine, ResultBuilder
from ea_generalized_whatif.errors import ExplanationError, PlanningError
from ea_generalized_whatif.explanation import NumericDriftGuard
from ea_generalized_whatif.explanation import AgentExplainer
from ea_generalized_whatif.planning.agent_planner import parse_json_object


def test_planner_parses_plain_or_fenced_json():
    assert parse_json_object('{"status":"unsupported"}')["status"] == "unsupported"
    assert (
        parse_json_object('```json\n{"status":"unsupported"}\n```')["status"]
        == "unsupported"
    )


def test_planner_rejects_non_json():
    with pytest.raises(PlanningError):
        parse_json_object("I cannot provide a plan")


def test_numeric_guard_accepts_locked_numbers(registries, plan_12, aggregate_data):
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "three years to one year", plan_12, aggregate_data
    )
    NumericDriftGuard().validate(
        "The baseline is 100 customers and customer size is $3,000. "
        "The calculated target-term value is $1,000.",
        locked,
    )


def test_numeric_guard_rejects_invented_number(registries, plan_12, aggregate_data):
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "three years to one year", plan_12, aggregate_data
    )
    with pytest.raises(ExplanationError):
        NumericDriftGuard().validate("Customer count will increase by 17%.", locked)


def test_numeric_guard_ignores_numbered_list_markers(
    registries, plan_12, aggregate_data
):
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "three years to one year", plan_12, aggregate_data
    )
    NumericDriftGuard().validate(
        "### 1. Baseline customers are 100.\n### 2. Scenario customer count is unavailable.",
        locked,
    )


def test_numeric_guard_accepts_positive_rounded_decrease_magnitudes(
    registries, plan_12, aggregate_data
):
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "three years to one year", plan_12, aggregate_data
    )
    NumericDriftGuard().validate(
        "Customer size decreases by $2,000.00, or 66.67%.", locked
    )


class UnusedAgent:
    pass


def test_explanation_prompt_excludes_other_policy_totals(
    registries, plan_12, aggregate_data
):
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "three years to one year", plan_12, aggregate_data
    )
    prompt = AgentExplainer(UnusedAgent(), registries).build_prompt(plan_12, locked)
    assert "baseline_by_customer_policy" not in prompt
    assert "total_tcv_usd" not in prompt
    assert "approved_explanation_view" in prompt
