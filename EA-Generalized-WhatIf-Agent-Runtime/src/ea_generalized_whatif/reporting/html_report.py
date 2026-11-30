"""Generate a self-contained HTML report from the governed runtime output."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Mapping


def _text(value: Any) -> str:
    return html.escape(str(value))


def _json(value: Any) -> str:
    return html.escape(json.dumps(value, indent=2, default=str))


def _percentage(value: float) -> str:
    return f"{value:,.2f}%"


def _list(items: list[Any]) -> str:
    if not items:
        return '<p class="muted">None</p>'
    return "<ul>" + "".join(f"<li>{_text(item)}</li>" for item in items) + "</ul>"


def _metric_card(metric_id: str, metric: Mapping[str, Any]) -> str:
    presentation = metric.get("presentation", {})
    baseline = presentation.get("baseline", metric.get("baseline", {}).get("value"))
    scenario = presentation.get("scenario", metric.get("scenario", {}).get("value"))
    change = presentation.get("change", "Unavailable")
    baseline_evidence = metric.get("baseline", {}).get("evidence", "unknown")
    scenario_evidence = metric.get("scenario", {}).get("evidence", "unknown")
    reason = metric.get("scenario", {}).get("reason")
    annualized = metric.get("annualized_comparison")
    annualized_html = ""
    if annualized:
        annualized_html = f"""
        <div class="annualized">
          <strong>Annualized comparison</strong>
          <span>Baseline: {_text(presentation.get('annualized_baseline', annualized.get('baseline')))}</span>
          <span>Scenario: {_text(presentation.get('annualized_scenario', annualized.get('scenario')))}</span>
          <span>Change: {_text(presentation.get('annualized_change', annualized.get('delta_percent')))}</span>
        </div>
        """
    reason_html = f'<p class="notice">{_text(reason)}</p>' if reason else ""
    range_rows = metric.get("assumption_range") or []
    range_html = ""
    if range_rows:
        rows = "".join(
            "<tr>"
            f"<td>{_text(item['label'])}</td>"
            f"<td>{_text(_percentage(float(item['change_percent'])))}</td>"
            f"<td>{_text(item['presentation'])}</td>"
            f"<td>{_text(item['evidence'])}</td>"
            "</tr>"
            for item in range_rows
        )
        range_html = f"""
        <div class="range"><strong>Assumption sensitivity range</strong>
        <table><thead><tr><th>Case</th><th>Change</th><th>Customers</th><th>Evidence</th></tr></thead><tbody>{rows}</tbody></table>
        </div>
        """
    simulation = metric.get("monte_carlo")
    simulation_html = ""
    if simulation:
        summary = simulation["presentation"]
        histogram = simulation["histogram"]
        max_count = max(item["count"] for item in histogram) or 1
        bars = "".join(
            f"""
            <div class="hist-row">
              <span>{_text(f"{item['lower']:,.0f}–{item['upper']:,.0f}")}</span>
              <div class="hist-track"><div class="hist-bar" style="width:{item['count'] / max_count * 100:.2f}%"></div></div>
              <small>{_text(f"{item['probability'] * 100:.1f}%")}</small>
            </div>
            """
            for item in histogram
        )
        simulation_html = f"""
        <div class="simulation">
          <strong>Monte Carlo assumption-based sensitivity</strong>
          <div class="simulation-grid">
            <div><span>P10</span><strong>{_text(summary['p10'])}</strong></div>
            <div><span>P50</span><strong>{_text(summary['p50'])}</strong></div>
            <div><span>Mean</span><strong>{_text(summary['mean'])}</strong></div>
            <div><span>P90</span><strong>{_text(summary['p90'])}</strong></div>
            <div><span>Probability above baseline</span><strong>{_text(summary['probability_above_baseline'])}</strong></div>
          </div>
          <p class="muted">{_text(simulation['iterations'])} iterations · seed {_text(simulation['random_seed'])} · {_text(simulation['evidence'])} · historically validated: {_text(simulation['historically_validated'])}</p>
          <div class="histogram">{bars}</div>
        </div>
        """
    return f"""
    <article class="metric-card">
      <h3>{_text(metric.get('label', metric_id))}</h3>
      <div class="metric-grid">
        <div><span class="metric-label">Baseline</span><strong>{_text(baseline)}</strong><small>{_text(baseline_evidence)}</small></div>
        <div><span class="metric-label">Scenario</span><strong>{_text(scenario)}</strong><small>{_text(scenario_evidence)}</small></div>
        <div><span class="metric-label">Change</span><strong>{_text(change)}</strong><small>{_text(metric.get('unit', ''))}</small></div>
      </div>
      {reason_html}
      {annualized_html}
      {range_html}
      {simulation_html}
    </article>
    """


def _quality_table(quality: Mapping[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{_text(key.replace('_', ' ').title())}</td><td>{_text(f'{value:,}' if isinstance(value, int) else value)}</td></tr>"
        for key, value in quality.items()
    )
    return f"<table><thead><tr><th>Check</th><th>Value</th></tr></thead><tbody>{rows}</tbody></table>"


def _formula_table(formulas: list[Mapping[str, Any]]) -> str:
    if not formulas:
        return '<p class="muted">No formulas were executed.</p>'
    rows = "".join(
        "<tr>"
        f"<td>{_text(item.get('metric', ''))}</td>"
        f"<td>{_text(item.get('formula_id', ''))}</td>"
        f"<td>{_text(item.get('version', ''))}</td>"
        f"<td>{_text(item.get('evidence_type', ''))}</td>"
        "</tr>"
        for item in formulas
    )
    return f"<table><thead><tr><th>Metric</th><th>Formula</th><th>Version</th><th>Evidence</th></tr></thead><tbody>{rows}</tbody></table>"


def render_html_report(output: Mapping[str, Any]) -> str:
    locked = output["locked_result"]
    result = locked["payload"]
    scenario = result["scenario"]
    explanation = output.get("explanation", {})
    explanation_text = explanation.get("text")
    if explanation_text:
        explanation_html = f'<div class="explanation">{_text(explanation_text).replace(chr(10), "<br>")}</div>'
    else:
        explanation_html = (
            '<div class="notice">Agent explanation is not available. '
            + _text(explanation.get("error") or "No explanation was requested.")
            + "</div>"
        )
    metric_cards = "".join(
        _metric_card(metric_id, metric)
        for metric_id, metric in result["metrics"].items()
    )
    assumptions = result.get("assumptions", {})
    assumption_context = result.get("assumption_context", {})
    assumptions_html = (
        f"<pre>{_json({'values': assumptions, 'context': assumption_context})}</pre>"
        if assumptions
        else '<p class="muted">No explicit behavioral assumptions were supplied.</p>'
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>EA What-If Result</title>
  <style>
    :root {{ --navy:#102a43; --blue:#1677ff; --light:#f4f7fb; --border:#d9e2ec; --muted:#627d98; --green:#18794e; --amber:#9a6700; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:var(--light); color:#243b53; font-family:Segoe UI, Arial, sans-serif; line-height:1.5; }}
    header {{ background:linear-gradient(120deg,var(--navy),#245b89); color:white; padding:32px max(24px,calc((100% - 1120px)/2)); }}
    header h1 {{ margin:0 0 8px; }}
    header p {{ margin:4px 0; max-width:900px; }}
    main {{ max-width:1120px; margin:24px auto; padding:0 20px 40px; }}
    section {{ background:white; border:1px solid var(--border); border-radius:12px; padding:22px; margin:18px 0; box-shadow:0 3px 12px rgba(16,42,67,.06); }}
    h2 {{ color:var(--navy); margin-top:0; }}
    h3 {{ color:var(--navy); }}
    .status {{ display:inline-block; padding:4px 10px; border-radius:999px; background:#e6f6ee; color:var(--green); font-weight:700; text-transform:uppercase; font-size:12px; }}
    .metric-card {{ border:1px solid var(--border); border-radius:10px; padding:18px; margin:14px 0; }}
    .metric-card h3 {{ margin-top:0; }}
    .metric-grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:14px; }}
    .metric-grid > div {{ background:#f8fafc; border-radius:8px; padding:14px; display:flex; flex-direction:column; }}
    .metric-label, small {{ color:var(--muted); }}
    .metric-grid strong {{ font-size:20px; margin:4px 0; }}
    .annualized {{ display:flex; flex-wrap:wrap; gap:16px; border-top:1px solid var(--border); margin-top:16px; padding-top:14px; }}
    .range {{ border-top:1px solid var(--border); margin-top:16px; padding-top:14px; }}
    .simulation {{ border-top:1px solid var(--border); margin-top:16px; padding-top:14px; }}
    .simulation-grid {{ display:grid; grid-template-columns:repeat(5,1fr); gap:10px; margin:12px 0; }}
    .simulation-grid > div {{ background:#f8fafc; border-radius:8px; padding:10px; display:flex; flex-direction:column; }}
    .simulation-grid span {{ color:var(--muted); font-size:12px; }}
    .hist-row {{ display:grid; grid-template-columns:150px 1fr 55px; align-items:center; gap:10px; margin:5px 0; }}
    .hist-track {{ height:12px; background:#e8eef5; border-radius:8px; overflow:hidden; }}
    .hist-bar {{ height:100%; background:var(--blue); border-radius:8px; }}
    .notice {{ background:#fff8e6; border-left:4px solid #e6a700; padding:12px; border-radius:4px; }}
    .explanation {{ white-space:normal; background:#f8fafc; padding:16px; border-radius:8px; }}
    table {{ width:100%; border-collapse:collapse; }}
    th,td {{ text-align:left; border-bottom:1px solid var(--border); padding:10px; }}
    th {{ background:#f8fafc; color:var(--navy); }}
    pre {{ overflow:auto; padding:14px; background:#0b1f33; color:#e6edf3; border-radius:8px; }}
    details summary {{ cursor:pointer; color:var(--blue); font-weight:600; }}
    .muted {{ color:var(--muted); }}
    .hash {{ word-break:break-all; font-family:Consolas, monospace; font-size:12px; }}
    @media(max-width:760px) {{ .metric-grid,.simulation-grid {{ grid-template-columns:1fr; }} .hist-row {{ grid-template-columns:110px 1fr 45px; }} }}
  </style>
</head>
<body>
  <header>
    <span class="status">{_text(result['status'])}</span>
    <h1>EA What-If Analysis</h1>
    <p>{_text(result['question'])}</p>
    <p>Lens: {_text(scenario['lens'].title())} · Duration: {_text(scenario['baseline_duration_months'])} to {_text(scenario['target_duration_months'])} months · Customer policy: {_text(scenario['customer_policy'])}</p>
  </header>
  <main>
    <section><h2>Numerical results</h2>{metric_cards}</section>
    <section><h2>Agent explanation</h2><p>Status: <strong>{_text(explanation.get('status', 'unknown'))}</strong></p>{explanation_html}</section>
    <section><h2>Assumptions</h2>{assumptions_html}</section>
    <section><h2>Limitations</h2>{_list(result.get('limitations', []))}</section>
    <section><h2>Data quality</h2>{_quality_table(result.get('data_quality', {}))}</section>
    <section><h2>Formula provenance</h2>{_formula_table(result.get('formula_provenance', []))}</section>
    <section><h2>Simulation provenance</h2><pre>{_json(result.get('simulation_provenance', []))}</pre></section>
    <section>
      <h2>Result integrity</h2>
      <p class="hash">SHA-256: {_text(locked['sha256'])}</p>
      <details><summary>Show complete JSON output</summary><pre>{_json(output)}</pre></details>
    </section>
  </main>
</body>
</html>
"""


def write_html_report(output: Mapping[str, Any], path: str | Path) -> Path:
    destination = Path(path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(render_html_report(output), encoding="utf-8")
    return destination
