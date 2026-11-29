import pytest

from ea_generalized_whatif.calculation import FormulaEngine, ResultBuilder
from ea_generalized_whatif.errors import ExplanationError, PlanningError
from ea_generalized_whatif.explanation import NumericDriftGuard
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
        "1. Baseline customers are 100.\n2. Scenario customer count is unavailable.",
        locked,
    )
