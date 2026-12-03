"""Streamlit entry point for the EA Growth and Operation Cost Agents."""

from __future__ import annotations

import streamlit as st

from ea_multi_agent_streamlit.config import (
    AGENTS,
    APP_TITLE,
    DEFAULT_QUESTION,
    SNOWFLAKE,
)
from ea_multi_agent_streamlit.models import CombinedReport
from ea_multi_agent_streamlit.reporting import (
    build_html_report,
    build_pdf_report,
    report_filename,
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


def _render_result(report: CombinedReport) -> None:
    successful = sum(result.succeeded for result in report.results)
    if successful == len(report.results):
        st.success("Both Agent analyses completed successfully.")
    elif successful:
        st.warning("One Agent completed; the other Agent returned an error.")
    else:
        st.error("Neither Agent returned a usable response.")

    tabs = st.tabs([result.display_name for result in report.results])
    for tab, result in zip(tabs, report.results, strict=True):
        with tab:
            top = st.columns([1, 1, 4])
            top[0].metric("Status", result.status.title())
            top[1].metric("Elapsed", f"{result.elapsed_seconds:.2f}s")
            if result.response_text:
                st.markdown(result.response_text)
            else:
                st.error(result.error or "The Agent returned no response.")
            if result.warnings:
                with st.expander("Snowflake warnings"):
                    for warning in result.warnings:
                        st.warning(warning)

    st.divider()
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


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="📊", layout="wide")
    _page_styles()
    runtime = detect_runtime()

    st.title(APP_TITLE)
    st.caption(
        "Submit one business question to the Growth Analysis and Operation Cost "
        "Agents. Both responses are shown separately and exported together."
    )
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

    if st.button("Run both Agent analyses", type="primary", use_container_width=True):
        if not question.strip():
            st.error("Enter a business question before running the analysis.")
        else:
            spinner_message = (
                "Running the Growth and Operation Cost Agents in Snowflake..."
                if runtime.is_container
                else "Opening Snowflake SSO and running the Growth and Operation Cost Agents..."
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
