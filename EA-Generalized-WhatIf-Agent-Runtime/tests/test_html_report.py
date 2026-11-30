from ea_generalized_whatif.calculation import FormulaEngine, ResultBuilder
from ea_generalized_whatif.assumptions import AssumptionResolver
from ea_generalized_whatif.reporting import render_html_report, write_html_report


def output_for(registries, plan_12, aggregate_data):
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "What if duration changes from three years to one year?",
        plan_12,
        aggregate_data,
    )
    return {
        "plan": plan_12,
        "locked_result": locked.as_dict(),
        "explanation": {
            "status": "complete",
            "text": "Customer size decreases, while customer count is unavailable.",
            "error": None,
        },
        "diagnostics": {},
    }


def test_html_report_contains_metrics_explanation_and_raw_json(
    registries, plan_12, aggregate_data
):
    report = render_html_report(output_for(registries, plan_12, aggregate_data))
    assert "EA What-If Analysis" in report
    assert "Number of Customers" in report
    assert "Customer Size" in report
    assert "$3,000.00" in report
    assert "$1,000.00" in report
    assert "Customer size decreases" in report
    assert "Show complete JSON output" in report


def test_html_report_escapes_agent_text(registries, plan_12, aggregate_data):
    output = output_for(registries, plan_12, aggregate_data)
    output["explanation"]["text"] = "<script>alert('unsafe')</script>"
    report = render_html_report(output)
    assert "<script>" not in report
    assert "&lt;script&gt;" in report


def test_html_report_is_written_to_requested_path(
    tmp_path, registries, plan_12, aggregate_data
):
    destination = tmp_path / "reports" / "result.html"
    written = write_html_report(
        output_for(registries, plan_12, aggregate_data), destination
    )
    assert written == destination.resolve()
    assert destination.read_text(encoding="utf-8").startswith("<!doctype html>")


def test_html_report_renders_registry_assumption_range(
    registries, plan_12, aggregate_data
):
    plan = dict(plan_12)
    plan["formula_ids"] = [
        *plan_12["formula_ids"],
        "percentage_adjustment_v1",
    ]
    values, context = AssumptionResolver(registries).resolve(
        plan, {}, use_registry_default=True
    )
    locked = ResultBuilder(registries, FormulaEngine(registries)).build(
        "question",
        plan,
        aggregate_data,
        values,
        assumption_context=context,
    )
    report = render_html_report(
        {
            "plan": plan,
            "locked_result": locked.as_dict(),
            "explanation": {"status": "not_requested", "text": None, "error": None},
            "diagnostics": {},
        }
    )
    assert "Assumption sensitivity range" in report
    assert "Monte Carlo assumption-based sensitivity" in report
    assert "Probability above baseline" in report
    assert "Simulation provenance" in report
    assert "Downside" in report
    assert "Moderate" in report
    assert "105" in report
