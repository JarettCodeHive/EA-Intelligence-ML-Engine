"""Streamlit entry point for the EA Growth and Operation Cost Agents."""

from __future__ import annotations

import streamlit as st

from ea_multi_agent_streamlit.config import (
    AGENTS,
    APP_TITLE,
    DEFAULT_QUESTION,
    SNOWFLAKE,
)
from ea_multi_agent_streamlit.models import AgentResult, CombinedReport
from ea_multi_agent_streamlit.reporting import (
    build_html_report,
    build_pdf_report,
    report_filename,
)
from ea_multi_agent_streamlit.response_contract import (
    AGENT_PARAMETER_SPECS,
    build_reanalysis_prompt,
    parse_agent_response,
)
from ea_multi_agent_streamlit.runtime import detect_runtime
from ea_multi_agent_streamlit.service import MultiAgentAnalysisService


def _page_styles() -> None:
    st.markdown(
        """
        <style>
        .block-container { max-width: 1500px; padding-top: 2rem; }
        .agent-card {
            border: 1px solid #d8dee8; border-radius: 10px; padding: .85rem 1rem;
            background: #f8fafc; margin-bottom: 1rem;
        }
        .agent-card strong { color: #12233f; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_agent_summary() -> None:
    columns = st.columns(len(AGENTS))
    for column, agent in zip(columns, AGENTS, strict=True):
        with column:
            st.markdown(
                f'<div class="agent-card"><strong>{agent.display_name}</strong><br>'
                f"{agent.description}</div>",
                unsafe_allow_html=True,
            )


def _render_downloads(report: CombinedReport) -> None:
    st.subheader("Download combined report")
    html_report = build_html_report(report)
    downloads = st.columns(2)
    downloads[0].download_button(
        "Download HTML",
        data=html_report,
        file_name=report_filename("ea_multi_agent_analysis", report, "html"),
        mime="text/html",
        use_container_width=True,
    )
    try:
        pdf_report = build_pdf_report(report)
    except Exception as exc:
        downloads[1].error(f"PDF generation failed: {type(exc).__name__}: {exc}")
    else:
        downloads[1].download_button(
            "Download PDF",
            data=pdf_report,
            file_name=report_filename("ea_multi_agent_analysis", report, "pdf"),
            mime="application/pdf",
            use_container_width=True,
        )


def _render_editable_parameters(
    report: CombinedReport, result: AgentResult
) -> dict[str, str]:
    specs = AGENT_PARAMETER_SPECS.get(result.key, ())
    if not specs:
        return {}

    parsed = parse_agent_response(result.key, result.response_text)
    st.subheader("User-editable parameters")
    st.caption(
        "Values returned by the Agent are prefilled. Parameters not returned by "
        "the Agent remain blank and can still be entered by the user."
    )
    columns = st.columns(2)
    report_key = report.generated_at.strftime("%Y%m%d%H%M%S%f")
    values: dict[str, str] = {}
    for index, spec in enumerate(specs):
        values[spec.key] = columns[index % 2].text_input(
            spec.label,
            value=parsed.parameter_values.get(spec.key, ""),
            help=f"Expected unit: {spec.unit}",
            key=f"editable_{report_key}_{result.key}_{spec.key}",
        )
    return values


def _replace_result(
    report: CombinedReport, replacement: AgentResult
) -> CombinedReport:
    return CombinedReport(
        question=report.question,
        generated_at=report.generated_at,
        results=tuple(
            replacement if result.key == replacement.key else result
            for result in report.results
        ),
    )


def _run_section_analysis(
    report: CombinedReport,
    result: AgentResult,
    parameter_values: dict[str, str],
) -> None:
    agent = next((item for item in AGENTS if item.key == result.key), None)
    if agent is None:
        st.error(f"No Agent configuration exists for {result.display_name}.")
        return

    prompt = build_reanalysis_prompt(report.question, result.key, parameter_values)
    runtime = detect_runtime()
    with st.spinner(f"Re-running {result.display_name} with the edited values..."):
        replacement = MultiAgentAnalysisService(
            SNOWFLAKE, (agent,), runtime=runtime
        ).run_agent(agent, prompt)
    st.session_state["combined_report"] = _replace_result(report, replacement)
    st.rerun()


def _render_section_downloads(report: CombinedReport, result: AgentResult) -> None:
    section_report = CombinedReport(
        question=report.question,
        generated_at=report.generated_at,
        results=(result,),
    )
    st.subheader("Download this analysis")
    downloads = st.columns(2)
    downloads[0].download_button(
        "Download HTML",
        data=build_html_report(section_report),
        file_name=report_filename(f"ea_{result.key}_analysis", section_report, "html"),
        mime="text/html",
        use_container_width=True,
        key=f"download_html_{result.key}_{report.generated_at.timestamp()}",
    )
    try:
        pdf_report = build_pdf_report(section_report)
    except Exception as exc:
        downloads[1].error(f"PDF generation failed: {type(exc).__name__}: {exc}")
    else:
        downloads[1].download_button(
            "Download PDF",
            data=pdf_report,
            file_name=report_filename(f"ea_{result.key}_analysis", section_report, "pdf"),
            mime="application/pdf",
            use_container_width=True,
            key=f"download_pdf_{result.key}_{report.generated_at.timestamp()}",
        )


def _render_result(report: CombinedReport) -> None:
    _render_downloads(report)
    st.divider()

    successful = sum(result.succeeded for result in report.results)
    if successful == len(report.results):
        st.success("Both Analyses completed successfully.")
    elif successful:
        st.warning("One Agent completed; the other Agent returned an error.")
    else:
        st.error("Neither Agent returned a usable response.")

    tabs = st.tabs([result.display_name for result in report.results])
    for tab, result in zip(tabs, report.results, strict=True):
        with tab:
            parameter_values = _render_editable_parameters(report, result)
            if st.button(
                "Run analysis",
                type="primary",
                use_container_width=True,
                key=(
                    f"run_analysis_{result.key}_"
                    f"{report.generated_at.strftime('%Y%m%d%H%M%S%f')}"
                ),
            ):
                _run_section_analysis(report, result, parameter_values)
            st.divider()
            st.subheader("Agent response")
            top = st.columns([1, 1, 4])
            top[0].metric("Status", result.status.title())
            top[1].metric("Elapsed", f"{result.elapsed_seconds:.2f}s")
            if result.response_text:
                parsed = parse_agent_response(result.key, result.response_text)
                st.markdown(parsed.analysis_markdown)
            else:
                st.error(result.error or "The Agent returned no response.")
            if result.warnings:
                with st.expander("Snowflake warnings"):
                    for warning in result.warnings:
                        st.warning(warning)
            st.divider()
            _render_section_downloads(report, result)


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="📊", layout="wide")
    _page_styles()
    runtime = detect_runtime()

    st.title(APP_TITLE)
    _render_agent_summary()

    with st.sidebar:
        st.header("Execution environment")
        st.write("Runtime", runtime.display_name)
        if runtime.is_container:
            st.write("Authentication", "Snowflake session token")
            st.write("Host", runtime.snowflake_host)
        else:
            st.write("Authentication", "Browser SSO")
            st.write("Account", SNOWFLAKE.account)
            st.write("Role", SNOWFLAKE.role)
            st.write("Warehouse", SNOWFLAKE.warehouse)
        with st.expander("Configured Agent objects"):
            for agent in AGENTS:
                st.code(agent.qualified_name, language=None)
        if runtime.is_container:
            st.info(
                "The application uses the signed-in Snowflake session. No separate "
                "browser SSO prompt is required."
            )
        else:
            st.info(
                "The first analysis run opens the Cisco/Snowflake browser login. "
                "One connection is reused for both Agent calls."
            )

    question = st.text_area(
        "Business what-if question",
        value=DEFAULT_QUESTION,
        height=120,
        placeholder="Enter the scenario that both Agents should analyze.",
    )

    if st.button("Run Analyses", type="primary", use_container_width=True):
        if not question.strip():
            st.error("Enter a business question before running the analysis.")
        else:
            spinner_message = (
                "Running the Growth and Operation Cost analyses in Snowflake..."
                if runtime.is_container
                else "Opening Snowflake SSO and running the Growth and Operation Cost analyses..."
            )
            with st.spinner(spinner_message):
                try:
                    report = MultiAgentAnalysisService(
                        SNOWFLAKE, AGENTS, runtime=runtime
                    ).run(question)
                except Exception as exc:
                    st.error(f"Analysis failed: {type(exc).__name__}: {exc}")
                else:
                    st.session_state["combined_report"] = report

    report = st.session_state.get("combined_report")
    if isinstance(report, CombinedReport):
        _render_result(report)


if __name__ == "__main__":
    main()
