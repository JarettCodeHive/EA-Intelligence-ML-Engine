import pytest

from ea_generalized_whatif.orchestration import WhatIfOrchestrator
from ea_generalized_whatif.errors import ExplanationRejected


class FakeRepository:
    def __init__(self, data):
        self.data = data

    def execute(self, session, plan):
        return self.data


class FailingExplainer:
    def explain(self, connection, plan, locked):
        raise RuntimeError("Agent service unavailable")


class RejectedExplainer:
    def explain(self, connection, plan, locked):
        raise ExplanationRejected(
            "unsupported number",
            explanation="An unsupported 17% appeared.",
            raw_response={"content": [{"type": "text", "text": "rejected"}]},
        )


def test_orchestrator_runs_with_validated_plan_and_no_agent_calls(
    settings, registries, plan_24, aggregate_data
):
    orchestrator = WhatIfOrchestrator(settings, registries)
    orchestrator.repository = FakeRepository(aggregate_data)
    output = orchestrator.run(
        object(),
        "What if minimum duration changes from three years to two years?",
        plan_override=plan_24,
        explain=False,
    )
    assert output["diagnostics"]["planning_agent_called"] is False
    assert output["diagnostics"]["explanation_agent_called"] is False
    assert (
        output["locked_result"]["payload"]["metrics"]["customer_size"]["scenario"][
            "value"
        ]
        == 2000
    )
    count = output["locked_result"]["payload"]["metrics"]["number_of_customers"]
    assert count["scenario"]["value"] == 105
    assert [item["scenario_value"] for item in count["assumption_range"]] == pytest.approx([
        95,
        100,
        105,
        110,
    ])
    assert output["diagnostics"]["assumption_source"] == "registry_default"
    simulation = count["monte_carlo"]
    assert simulation["iterations"] == 10000
    assert simulation["customer_count"]["p10"] < simulation["customer_count"]["p50"]
    assert simulation["customer_count"]["p50"] < simulation["customer_count"]["p90"]
    assert output["locked_result"]["payload"]["simulation_provenance"]


def test_orchestrator_can_disable_default_assumptions(
    settings, registries, plan_24, aggregate_data
):
    orchestrator = WhatIfOrchestrator(settings, registries)
    orchestrator.repository = FakeRepository(aggregate_data)
    output = orchestrator.run(
        object(),
        "What if minimum duration changes from three years to two years?",
        plan_override=plan_24,
        explain=False,
        use_default_assumptions=False,
    )
    count = output["locked_result"]["payload"]["metrics"]["number_of_customers"]
    assert count["scenario"]["evidence"] == "unavailable"
    assert "monte_carlo" not in count
    assert output["diagnostics"]["assumption_source"] == "none"


def test_orchestrator_preserves_locked_result_when_explanation_fails(
    settings, registries, plan_24, aggregate_data
):
    orchestrator = WhatIfOrchestrator(settings, registries)
    orchestrator.repository = FakeRepository(aggregate_data)
    orchestrator.explainer = FailingExplainer()
    output = orchestrator.run(
        object(),
        "What if minimum duration changes from three years to two years?",
        plan_override=plan_24,
        explain=True,
    )
    assert output["explanation"]["status"] == "unavailable"
    assert output["locked_result"]["payload"]["metrics"]["customer_size"]


def test_rejected_explanation_records_that_raw_response_was_received(
    settings, registries, plan_24, aggregate_data
):
    orchestrator = WhatIfOrchestrator(settings, registries)
    orchestrator.repository = FakeRepository(aggregate_data)
    orchestrator.explainer = RejectedExplainer()
    output = orchestrator.run(
        object(),
        "What if minimum duration changes from three years to two years?",
        plan_override=plan_24,
        explain=True,
    )
    assert output["explanation"]["status"] == "rejected"
    assert output["diagnostics"]["raw_explanation_response_available"] is True
