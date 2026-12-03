from datetime import datetime, timezone

from ea_multi_agent_streamlit.models import AgentResult, CombinedReport
from ea_multi_agent_streamlit.reporting import build_html_report, build_pdf_report


def _report() -> CombinedReport:
    response = """# Growth Analysis

| Metric | Value |
|---|---:|
| Customers | 13,200.00 |

- Result is calculated.

<script>alert('not rendered')</script>
"""
    return CombinedReport(
        question="What if the minimum term changes?",
        generated_at=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc),
        results=(
            AgentResult(
                key="growth",
                display_name="Growth Analysis Agent",
                qualified_name="DB.SCHEMA.GROWTH_AGENT",
                status="complete",
                response_text=response,
                elapsed_seconds=1.25,
            ),
            AgentResult(
                key="ops_cost",
                display_name="Operation Cost Agent",
                qualified_name="DB.SCHEMA.OPS_AGENT",
                status="error",
                response_text=None,
                elapsed_seconds=0.5,
                error="Test failure",
            ),
        ),
    )


def test_html_contains_both_agent_sections_and_escapes_raw_html():
    report = _report()
    html = build_html_report(report).decode("utf-8")
    assert "Growth Analysis Agent" in html
    assert "Operation Cost Agent" in html
    assert "Test failure" in html
    assert report.question in html
    assert "&lt;script&gt;" in html
    assert "<script>alert" not in html


def test_pdf_is_generated_in_memory():
    pdf = build_pdf_report(_report())
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1_000
