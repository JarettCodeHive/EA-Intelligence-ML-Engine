from ea_generalized_whatif.orchestration import WhatIfOrchestrator


class FakeRepository:
    def __init__(self, data):
        self.data = data

    def execute(self, session, plan):
        return self.data


class FailingExplainer:
    def explain(self, connection, plan, locked):
        raise RuntimeError("Agent service unavailable")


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
