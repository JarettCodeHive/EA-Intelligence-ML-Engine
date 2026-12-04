"""Generate downloadable combined HTML and PDF reports in memory."""

from __future__ import annotations

import html
import io
import re
from xml.sax.saxutils import escape as xml_escape

import markdown
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .models import AgentResult, CombinedReport
from .response_contract import parse_agent_response


def _safe_markdown(value: str) -> str:
    # Preserve Markdown syntax while preventing raw HTML supplied by an Agent
    # from being embedded in the downloadable report.
    return html.escape(value, quote=False)


def _result_markdown(result: AgentResult) -> str:
    if result.response_text:
        return parse_agent_response(result.key, result.response_text).analysis_markdown
    return f"**Agent call failed:** {result.error or 'No response was returned.'}"


def build_html_report(report: CombinedReport) -> bytes:
    sections: list[str] = []
    for result in report.results:
        body = markdown.markdown(
            _safe_markdown(_result_markdown(result)),
            extensions=["tables", "fenced_code", "sane_lists"],
            output_format="html5",
        )
        warnings = ""
        if result.warnings:
            warning_items = "".join(
                f"<li>{html.escape(value)}</li>" for value in result.warnings
            )
            warnings = f"<aside><strong>Warnings</strong><ul>{warning_items}</ul></aside>"
        sections.append(
            f"""
            <section class="agent-result">
              <header>
                <h2>{html.escape(result.display_name)}</h2>
                <span class="status {html.escape(result.status)}">{html.escape(result.status)}</span>
                <span class="elapsed">{result.elapsed_seconds:.2f} seconds</span>
              </header>
              <div class="agent-body">{body}</div>
              {warnings}
            </section>
            """
        )

    generated = report.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>EA Multi-Agent Analysis</title>
  <style>
    :root {{ --navy:#12233f; --blue:#1f6feb; --line:#d8dee8; --soft:#f5f7fb; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; color:#182033; background:#eef2f7; font:15px/1.55 Arial,sans-serif; }}
    main {{ width:min(1200px,94%); margin:32px auto; }}
    .report-header, .agent-result {{ background:white; border:1px solid var(--line); border-radius:12px; padding:24px; margin-bottom:20px; box-shadow:0 3px 12px rgba(18,35,63,.06); }}
    h1,h2,h3,h4 {{ color:var(--navy); margin-top:0; }}
    .question {{ padding:14px 16px; border-left:4px solid var(--blue); background:var(--soft); white-space:pre-wrap; }}
    .meta,.elapsed {{ color:#596579; }}
    .agent-result>header {{ display:flex; gap:12px; align-items:center; flex-wrap:wrap; border-bottom:1px solid var(--line); margin-bottom:18px; }}
    .agent-result>header h2 {{ margin-right:auto; }}
    .status {{ border-radius:999px; padding:3px 10px; text-transform:capitalize; background:#e8eef9; }}
    .status.complete {{ background:#daf5e3; color:#126b32; }}
    .status.error {{ background:#fde1e1; color:#9c2020; }}
    table {{ border-collapse:collapse; width:100%; margin:14px 0 22px; }}
    th,td {{ border:1px solid var(--line); padding:9px 10px; text-align:left; vertical-align:top; }}
    th {{ background:var(--soft); }}
    pre {{ overflow:auto; padding:14px; background:#101827; color:#f2f5fa; border-radius:7px; }}
    code {{ overflow-wrap:anywhere; }}
    aside {{ padding:12px 16px; border-left:4px solid #d89614; background:#fff8df; }}
    @media print {{ body {{ background:white; }} main {{ width:100%; margin:0; }} .report-header,.agent-result {{ box-shadow:none; break-inside:avoid-page; }} }}
  </style>
</head>
<body>
  <main>
    <section class="report-header">
      <h1>EA What-If Analysis</h1>
      <p class="meta">Generated {html.escape(generated)}</p>
      <h3>Business question</h3>
      <div class="question">{html.escape(report.question)}</div>
    </section>
    {''.join(sections)}
  </main>
</body>
</html>"""
    return document.encode("utf-8")


_LINK = re.compile(r"\[([^]]+)]\([^)]+\)")
_MARKERS = re.compile(r"(\*\*|__|`|~~)")


def _inline_plain(value: str) -> str:
    value = _LINK.sub(r"\1", value)
    return _MARKERS.sub("", value).strip()


def _table_rows(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        rows.append([_inline_plain(cell) for cell in cells])
    return rows


def _markdown_flowables(text: str, styles: dict[str, ParagraphStyle]) -> list[object]:
    lines = text.splitlines()
    flowables: list[object] = []
    index = 0
    in_code = False
    code_lines: list[str] = []

    while index < len(lines):
        line = lines[index].rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                flowables.append(Preformatted("\n".join(code_lines), styles["CodeBlock"]))
                flowables.append(Spacer(1, 3 * mm))
                code_lines = []
                in_code = False
            else:
                in_code = True
            index += 1
            continue
        if in_code:
            code_lines.append(line)
            index += 1
            continue
        if not stripped:
            flowables.append(Spacer(1, 2 * mm))
            index += 1
            continue

        if stripped.startswith("|") and "|" in stripped[1:]:
            table_lines: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index].strip())
                index += 1
            rows = _table_rows(table_lines)
            if rows:
                cell_rows = [
                    [Paragraph(xml_escape(cell), styles["TableCell"]) for cell in row]
                    for row in rows
                ]
                column_count = max(len(row) for row in cell_rows)
                for row in cell_rows:
                    row.extend([Paragraph("", styles["TableCell"])] * (column_count - len(row)))
                available = A4[0] - 30 * mm
                table = Table(
                    cell_rows,
                    colWidths=[available / column_count] * column_count,
                    repeatRows=1,
                    hAlign="LEFT",
                )
                table.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0F8")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#12233F")),
                            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B9C4D3")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                            ("TOPPADDING", (0, 0), (-1, -1), 5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ]
                    )
                )
                flowables.extend([table, Spacer(1, 4 * mm)])
            continue

        heading = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if heading:
            level = len(heading.group(1))
            flowables.append(
                Paragraph(
                    xml_escape(_inline_plain(heading.group(2))), styles[f"Heading{level}"]
                )
            )
            index += 1
            continue

        bullet = re.match(r"^[-*]\s+(.+)$", stripped)
        if bullet:
            flowables.append(
                Paragraph(
                    xml_escape(_inline_plain(bullet.group(1))),
                    styles["Bullet"],
                    bulletText="•",
                )
            )
            index += 1
            continue

        flowables.append(
            Paragraph(xml_escape(_inline_plain(stripped)), styles["BodyText"])
        )
        index += 1

    if code_lines:
        flowables.append(Preformatted("\n".join(code_lines), styles["CodeBlock"]))
    return flowables


def _pdf_styles() -> dict[str, ParagraphStyle]:
    sample = getSampleStyleSheet()
    return {
        "Title": ParagraphStyle(
            "EATitle",
            parent=sample["Title"],
            textColor=colors.HexColor("#12233F"),
            alignment=TA_CENTER,
            spaceAfter=12,
        ),
        "AgentTitle": ParagraphStyle(
            "AgentTitle",
            parent=sample["Heading1"],
            textColor=colors.HexColor("#1F4E79"),
            spaceBefore=8,
            spaceAfter=10,
        ),
        "Heading1": sample["Heading1"],
        "Heading2": sample["Heading2"],
        "Heading3": sample["Heading3"],
        "Heading4": sample["Heading4"],
        "BodyText": ParagraphStyle(
            "EABody", parent=sample["BodyText"], leading=14, spaceAfter=4
        ),
        "Bullet": ParagraphStyle(
            "EABullet",
            parent=sample["BodyText"],
            leftIndent=12,
            firstLineIndent=-7,
            leading=13,
            spaceAfter=2,
        ),
        "TableCell": ParagraphStyle(
            "TableCell", parent=sample["BodyText"], fontSize=7.5, leading=9
        ),
        "CodeBlock": ParagraphStyle(
            "CodeBlock",
            parent=sample["Code"],
            fontName="Courier",
            fontSize=7.5,
            leading=9,
            leftIndent=5,
        ),
        "Meta": ParagraphStyle(
            "Meta", parent=sample["BodyText"], textColor=colors.HexColor("#596579")
        ),
    }


def build_pdf_report(report: CombinedReport) -> bytes:
    output = io.BytesIO()
    styles = _pdf_styles()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="EA What-If Analysis",
        author="EA Multi-Agent Streamlit",
    )
    story: list[object] = [
        Paragraph("EA What-If Analysis", styles["Title"]),
        Paragraph(
            f"Generated {report.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            styles["Meta"],
        ),
        Spacer(1, 3 * mm),
        Paragraph("Business question", styles["Heading2"]),
        Paragraph(xml_escape(report.question), styles["BodyText"]),
        Spacer(1, 5 * mm),
    ]

    for position, result in enumerate(report.results):
        if position:
            story.append(PageBreak())
        story.append(Paragraph(xml_escape(result.display_name), styles["AgentTitle"]))
        story.append(
            Paragraph(
                f"Status: {xml_escape(result.status.title())} · "
                f"Elapsed: {result.elapsed_seconds:.2f} seconds",
                styles["Meta"],
            )
        )
        story.append(Spacer(1, 3 * mm))
        story.extend(_markdown_flowables(_result_markdown(result), styles))
        if result.warnings:
            story.append(Paragraph("Warnings", styles["Heading3"]))
            for warning in result.warnings:
                story.append(
                    Paragraph(xml_escape(warning), styles["Bullet"], bulletText="•")
                )

    document.build(story)
    return output.getvalue()


def report_filename(prefix: str, report: CombinedReport, extension: str) -> str:
    timestamp = report.generated_at.strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{timestamp}.{extension.lstrip('.')}"
