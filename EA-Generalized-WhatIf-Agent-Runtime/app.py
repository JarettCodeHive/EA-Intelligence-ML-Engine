"""Streamlit UI for the generalized EA what-if runtime."""

from __future__ import annotations

import streamlit as st

from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.data import SnowflakeClient
from ea_generalized_whatif.errors import WhatIfError
from ea_generalized_whatif.orchestration import WhatIfOrchestrator
from ea_generalized_whatif.registry import RegistryStore


DEFAULT_QUESTION = (
    "What if the minimum contract duration is reduced from three years to one year? "
    "Analyze Growth using number of customers and customer size."
)


def format_value(value, unit: str) -> str:
    if value is None:
        return "Unavailable"
    if unit.startswith("USD"):
        return f"${float(value):,.2f}"
    return f"{float(value):,.2f}"


def render_metric(metric: dict) -> None:
    st.subheader(metric["label"])
    columns = st.columns(3)
    columns[0].metric(
        "Baseline",
        format_value(metric["baseline"]["value"], metric["unit"]),
    )
    columns[1].metric(
        "Scenario",
        format_value(metric["scenario"]["value"], metric["unit"]),
    )
    delta = metric["delta"].get("percent")
    columns[2].metric("Change", "Unavailable" if delta is None else f"{delta:,.2f}%")
    st.caption(
        f"Baseline evidence: {metric['baseline']['evidence']} · "
        f"Scenario evidence: {metric['scenario']['evidence']}"
    )
    if metric["scenario"].get("reason"):
        st.info(metric["scenario"]["reason"])
    annualized = metric.get("annualized_comparison")
    if annualized:
        st.write(
            "Annualized comparison:",
            {
                "baseline": annualized["baseline"],
                "scenario": annualized["scenario"],
                "delta_percent": annualized["delta_percent"],
                "evidence": annualized["evidence"],
            },
        )
    assumption_range = metric.get("assumption_range")
    if assumption_range:
        st.write("Assumption sensitivity range")
        st.dataframe(assumption_range, use_container_width=True, hide_index=True)
    simulation = metric.get("monte_carlo")
    if simulation:
        st.write("Monte Carlo assumption-based sensitivity")
        summary = simulation["presentation"]
        columns = st.columns(5)
        columns[0].metric("P10", summary["p10"])
        columns[1].metric("P50", summary["p50"])
        columns[2].metric("Mean", summary["mean"])
        columns[3].metric("P90", summary["p90"])
        columns[4].metric(
            "Probability above baseline", summary["probability_above_baseline"]
        )
        chart_data = {
            f"{item['lower']:,.0f}–{item['upper']:,.0f}": item["probability"]
            for item in simulation["histogram"]
        }
        st.bar_chart(chart_data)
        st.caption(
            f"{simulation['iterations']:,} iterations · seed {simulation['random_seed']} · "
            f"{simulation['evidence']} · historically validated: "
            f"{simulation['historically_validated']}"
        )


def main() -> None:
    st.set_page_config(page_title="EA What-If", layout="wide")
    st.title("EA Generalized What-If Analysis")
    st.caption(
        "The Agent selects approved capabilities; Snowflake and the deterministic "
        "formula engine produce the locked numerical result."
    )
    question = st.text_area("What-if question", value=DEFAULT_QUESTION, height=100)
    with st.expander("Optional explicit testing assumptions"):
        use_count = st.checkbox("Apply a customer-count percentage assumption")
        count_pct = st.number_input("Customer-count change (%)", value=0.0)
        use_size = st.checkbox("Apply a customer-size percentage assumption")
        size_pct = st.number_input("Customer-size change (%)", value=0.0)

    if not st.button("Run analysis", type="primary"):
        return
    assumptions = {}
    if use_count:
        assumptions["customer_count_change_pct"] = count_pct
    if use_size:
        assumptions["customer_size_change_pct"] = size_pct

    try:
        settings = RuntimeSettings.from_env()
        registries = RegistryStore(settings.registry_dir)
        orchestrator = WhatIfOrchestrator(settings, registries)
        with st.spinner("Planning, calculating, and explaining..."):
            with SnowflakeClient(settings).connect() as connection:
                output = orchestrator.run(
                    connection,
                    question,
                    assumptions=assumptions,
                    explain=True,
                    use_default_assumptions=True,
                )
    except (WhatIfError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        return

    result = output["locked_result"]["payload"]
    st.success(f"Result status: {result['status']}")
    st.caption(f"Result integrity SHA-256: {output['locked_result']['sha256']}")
    st.header("Growth results")
    for metric in result["metrics"].values():
        render_metric(metric)
    st.header("Agent explanation")
    if output["explanation"]["text"]:
        st.write(output["explanation"]["text"])
    else:
        st.info("Explanation was not requested or is unavailable.")
        if output["explanation"].get("error"):
            st.warning(output["explanation"]["error"])
    with st.expander("Assumptions, limitations, and data quality"):
        st.write("Assumptions", result["assumptions"])
        st.write("Assumption context", result["assumption_context"])
        st.write("Limitations", result["limitations"])
        st.write("Data quality", result["data_quality"])
    with st.expander("Formula and query provenance"):
        st.write("Formula provenance", result["formula_provenance"])
        st.write("Simulation provenance", result["simulation_provenance"])
        st.write("Query provenance", result["query_provenance"])


if __name__ == "__main__":
    main()
