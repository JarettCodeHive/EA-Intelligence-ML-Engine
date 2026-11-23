"""
app.py
======
Layer 6 - Streamlit User Interface.
Layer 7 - Dynamic Lever Generation & Impact Analysis Dashboard.
Layer 8 - Baseline vs. Scenario Comparison Dashboard.

Run:
    streamlit run app.py

On launch the app loads the latest complete EA 3.0 baseline (FY26-Q3 by
default) and shows it as the default scenario until levers are moved.
"""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config as C
from circuit_client import (
    CircuitClient,
    CircuitError,
    build_scenario_payload,
    payload_fingerprint,
)
from scenario_engine import LEVERS, LEVER_ORDER, ScenarioEngine, parse_prompt

st.set_page_config(
    page_title="EA 3.0 What-If Scenario Modeling",
    page_icon="📊",
    layout="wide",
)

ACCENT = "#1f6feb"
POS = "#1a7f37"
NEG = "#cf222e"


# --------------------------------------------------------------------------
# Resources
# --------------------------------------------------------------------------
@st.cache_resource(show_spinner="Loading baselines and models ...")
def get_engine() -> ScenarioEngine:
    return ScenarioEngine(load_models=True)


@st.cache_resource(show_spinner=False)
def get_circuit_client() -> CircuitClient:
    return CircuitClient()


@st.cache_data(show_spinner=False)
def get_training_metrics() -> dict:
    if C.M_METRICS.exists():
        with open(C.M_METRICS, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return {}


@st.cache_data(show_spinner=False)
def get_extract_meta() -> dict:
    if C.F_EXTRACT_META.exists():
        with open(C.F_EXTRACT_META, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return {}


# --------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------
def fmt_usd(v: float) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    if a >= 1e9:
        return "${:,.2f}B".format(v / 1e9)
    if a >= 1e6:
        return "${:,.1f}M".format(v / 1e6)
    if a >= 1e3:
        return "${:,.0f}K".format(v / 1e3)
    return "${:,.0f}".format(v)


def fmt_value(v: float, kind: str) -> str:
    if v is None:
        return "n/a"
    if kind == "usd":
        return fmt_usd(v)
    if kind == "ratio":
        return "{:.2%}".format(v)
    return "{:,.0f}".format(v)


def fmt_delta(v: float, kind: str) -> str:
    if v is None:
        return "n/a"
    if kind == "usd":
        return ("+" if v >= 0 else "-") + fmt_usd(abs(v))
    if kind == "ratio":
        return "{:+.2f} pp".format(v * 100)
    return "{:+,.0f}".format(v)


def render_lens_metrics(result: dict, metric_fragments) -> None:
    """Repeat the relevant locked model values alongside a lens explanation."""
    metrics = [
        metric
        for metric in result["metrics"]
        if any(fragment in metric["metric"] for fragment in metric_fragments)
    ]
    if not metrics:
        st.metric("Numeric result", "Not available")
        return
    columns = st.columns(len(metrics))
    for column, metric in zip(columns, metrics):
        column.metric(
            metric["metric"],
            fmt_value(metric["scenario"], metric["format"]),
            fmt_delta(metric["absolute_impact"], metric["format"]),
        )
        column.caption(
            "Baseline {}".format(
                fmt_value(metric["baseline"], metric["format"])
            )
        )


def render_circuit_lens(explanation: dict, lens_id: str) -> None:
    lens = explanation.get("lenses", {}).get(lens_id, {})
    text = lens.get("explanation", "")
    if text:
        st.markdown(text)
    else:
        st.info(
            "CIRCUIT did not return a separate explanation for this lens. "
            "Review the overview and sources."
        )
    references = lens.get("references", [])
    if references:
        labels = []
        for reference in references:
            if isinstance(reference, dict):
                labels.append(
                    str(reference.get("title") or reference.get("id") or "source")
                )
            else:
                labels.append(str(reference))
        st.caption("Lens references: {}".format(", ".join(labels)))


# --------------------------------------------------------------------------
# Boot
# --------------------------------------------------------------------------
try:
    engine = get_engine()
except SystemExit as exc:
    st.error(str(exc))
    st.stop()

quarters = engine.available_quarters(include_forward=False)
if not quarters:
    st.error("No complete quarters found in the baseline cache.")
    st.stop()

st.title("EA 3.0 What-If Scenario Modeling")
st.caption(
    "Enterprise Agreement 3.0 software bookings only (SERVICE_FLG = 'N'). "
    "No A la Carte or other programme data is included in any baseline, model "
    "or scenario. Operating Cost is out of scope: no source table carries a "
    "cost measure."
)

# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
with st.sidebar:
    st.header("Scenario setup")

    show_forward = st.checkbox(
        "Include forward / partial quarters",
        value=False,
        help=(
            "FY26-Q4 onward contain forward bookings and are not complete "
            "actuals. Off by default."
        ),
    )
    quarter_options = engine.available_quarters(include_forward=show_forward)
    default_qid = engine.default_quarter()
    default_index = (
        quarter_options.index(default_qid) if default_qid in quarter_options
        else len(quarter_options) - 1
    )

    qid = st.selectbox(
        "Baseline quarter",
        options=quarter_options,
        index=default_index,
        format_func=lambda q: "{}  ({})".format(C.quarter_label(q), q),
    )

    st.divider()
    st.subheader("Model repository")
    for name, status in engine.model_status.items():
        icon = "✅" if status.startswith("loaded") else "⚠️"
        st.write("{} `model_{}.pkl` — {}".format(icon, name, status))
    if any(s == "missing" for s in engine.model_status.values()):
        st.warning(
            "Some models are missing. Levers that depend on them fall back to "
            "arithmetic on measured baselines; the app will say so."
        )

    meta = get_extract_meta()
    if meta.get("tcv_validation"):
        st.divider()
        st.subheader("Extract validation")
        for q, v in sorted(meta["tcv_validation"].items()):
            st.write(
                "{} {} {}".format(
                    "✅" if v.get("match") else "❌",
                    C.quarter_label(int(q)),
                    fmt_usd(v.get("actual")),
                )
            )

baseline = engine.baseline(qid)

# --------------------------------------------------------------------------
# What-If prompt
# --------------------------------------------------------------------------
st.subheader("1. Describe your What-If scenario")

EXAMPLES = [
    "What if we reduce discount by 2% and improve renewal rate by 3 points?",
    "Increase cross-sell rate by 5% and attach rate by 4%",
    "What if growth is 8% with 6% customer expansion?",
    "Lower discount 1.5pp, raise product adoption by 10%",
]

col_p, col_e = st.columns([3, 1])
with col_e:
    picked = st.selectbox("Example prompts", ["(type your own)"] + EXAMPLES, index=0)
with col_p:
    prompt = st.text_area(
        "Scenario prompt",
        value="" if picked == "(type your own)" else picked,
        height=80,
        placeholder=(
            "e.g. What if we reduce discount by 2% and improve renewal rate by 3 points?"
        ),
        label_visibility="collapsed",
    )

parsed = parse_prompt(prompt, baseline)

if prompt.strip():
    with st.expander("How your prompt was interpreted", expanded=True):
        for note in parsed["notes"]:
            st.write("• {}".format(note))

# --------------------------------------------------------------------------
# Dynamic lever generation
# --------------------------------------------------------------------------
st.subheader("2. Business levers")

mentioned = [k for k in LEVER_ORDER if k in parsed["mentioned"]]
others = [k for k in LEVER_ORDER if k not in mentioned]

if mentioned:
    st.caption(
        "Levers generated from your prompt: **{}**. The remaining levers are "
        "available below.".format(", ".join(LEVERS[k].label for k in mentioned))
    )
else:
    st.caption(
        "No lever keywords detected in the prompt, so all levers are shown."
    )

lever_values = {}


def render_lever(key: str, container):
    spec = LEVERS[key]
    seeded = parsed["levers"].get(key, spec.default)
    tag = {"model": "model-driven", "direct": "direct", "arithmetic": "measured-base"}[
        spec.resolution
    ]
    return container.slider(
        "{}  ·  _{}_".format(spec.label, tag),
        min_value=float(spec.min_value),
        max_value=float(spec.max_value),
        value=float(seeded),
        step=float(spec.step),
        help=spec.help,
        key="lever_{}".format(key),
    )


if mentioned:
    cols = st.columns(min(3, len(mentioned)))
    for i, key in enumerate(mentioned):
        lever_values[key] = render_lever(key, cols[i % len(cols)])

if others:
    with st.expander(
        "Other levers ({} available)".format(len(others)), expanded=not mentioned
    ):
        cols = st.columns(3)
        for i, key in enumerate(others):
            lever_values[key] = render_lever(key, cols[i % 3])

active = {k: v for k, v in lever_values.items() if abs(v) > 1e-9}

c1, c2 = st.columns([1, 5])
with c1:
    if st.button("Reset levers", use_container_width=True):
        for key in LEVER_ORDER:
            st.session_state["lever_{}".format(key)] = float(LEVERS[key].default)
        st.rerun()
with c2:
    if active:
        st.info(
            "Active: "
            + "   ".join(
                "**{}** {:+.2f}{}".format(
                    LEVERS[k].label.split(" (")[0], v,
                    "pp" if LEVERS[k].unit == "pp" else "%",
                )
                for k, v in active.items()
            )
        )
    else:
        st.success(
            "No levers applied. The figures below are the default baseline "
            "scenario for {}.".format(baseline["quarter_label"])
        )

# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------
result = engine.run_scenario(qid, lever_values)

for w in result["warnings"]:
    st.warning(w)

# --------------------------------------------------------------------------
# Baseline vs scenario comparison
# --------------------------------------------------------------------------
st.subheader("3. Baseline vs. Scenario — {}".format(baseline["quarter_label"]))

metric_cols = st.columns(len(result["metrics"]))
for col, m in zip(metric_cols, result["metrics"]):
    with col:
        st.metric(
            label=m["metric"],
            value=fmt_value(m["scenario"], m["format"]),
            delta=(
                fmt_delta(m["absolute_impact"], m["format"])
                if abs(m["absolute_impact"]) > 1e-9 else None
            ),
            delta_color=(
                "inverse" if "Discount" in m["metric"] else "normal"
            ),
        )
        st.caption("Baseline {}".format(fmt_value(m["baseline"], m["format"])))

rows = []
for m in result["metrics"]:
    rows.append(
        {
            "Metric": m["metric"],
            "Baseline": fmt_value(m["baseline"], m["format"]),
            "Scenario": fmt_value(m["scenario"], m["format"]),
            "Absolute Impact": fmt_delta(m["absolute_impact"], m["format"]),
            "% Impact": (
                "{:+.2f}%".format(m["pct_impact"])
                if m["pct_impact"] is not None else "n/a"
            ),
        }
    )
st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
st.caption(
    "A lower effective discount is a better commercial outcome, so its delta "
    "is coloured inversely."
)

if abs(result.get("discount_mix_drift_pp", 0.0)) > 0.01:
    st.caption(
        "Informational: `model_discount` implies a further **{:+.2f} pp** of "
        "mix / scale drift at this volume, which would put effective discount "
        "at **{:.2%}**. It is reported separately rather than folded into the "
        "headline, so the figure above matches the lever you set.".format(
            result["discount_mix_drift_pp"], result["discount_with_mix_drift"]
        )
    )

# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.markdown("**Bookings TCV — baseline vs scenario**")
    tcv = result["metrics"][0]
    fig = go.Figure(
        go.Bar(
            x=["Baseline", "Scenario"],
            y=[tcv["baseline"], tcv["scenario"]],
            marker_color=["#8c959f", ACCENT],
            text=[fmt_usd(tcv["baseline"]), fmt_usd(tcv["scenario"])],
            textposition="outside",
        )
    )
    fig.update_layout(height=340, margin=dict(t=20, b=20, l=10, r=10),
                      yaxis_title="USD", showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

with right:
    st.markdown("**TCV impact attribution**")
    if result["attribution"]:
        labels = ["Baseline"] + [a["lever"].split(" (")[0] for a in result["attribution"]] + ["Scenario"]
        measures = ["absolute"] + ["relative"] * len(result["attribution"]) + ["total"]
        values = (
            [tcv["baseline"]]
            + [a["delta_tcv"] for a in result["attribution"]]
            + [0]
        )
        fig = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=measures,
                x=labels,
                y=values,
                decreasing={"marker": {"color": NEG}},
                increasing={"marker": {"color": POS}},
                totals={"marker": {"color": ACCENT}},
            )
        )
        fig.update_layout(height=340, margin=dict(t=20, b=20, l=10, r=10),
                          yaxis_title="USD", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Move a lever to see the attribution waterfall.")

# --------------------------------------------------------------------------
# Attribution detail
# --------------------------------------------------------------------------
if result["attribution"]:
    st.subheader("4. Where the impact comes from")
    att = pd.DataFrame(
        [
            {
                "Lever": a["lever"],
                "Resolved by": a["resolution"],
                "TCV Impact": fmt_delta(a["delta_tcv"], "usd"),
                "Calculation": a["detail"],
            }
            for a in result["attribution"]
        ]
    )
    st.dataframe(att, use_container_width=True, hide_index=True)

    diag = result["diagnostics"]
    with st.expander("Model diagnostics for this scenario"):
        dv = diag.get("discount_volume", {})
        st.write(
            "**Discount volume response** — source: `{}`".format(dv.get("source"))
        )
        st.write("Multiplier on baseline TCV: `{:.4f}`".format(dv.get("multiplier", 1.0)))
        if dv.get("detail"):
            st.caption(dv["detail"])
        dd = diag.get("discount_drift", {})
        st.write(
            "**Effective-discount mix drift** — source: `{}`".format(dd.get("source"))
        )
        st.write("Drift: `{:+.3f} pp`".format(dd.get("drift_pp", 0.0)))
        if dd.get("detail"):
            st.caption(dd["detail"])

# --------------------------------------------------------------------------
# CIRCUIT grounded business explanation
# --------------------------------------------------------------------------
st.subheader("5. Business lens explanation")
st.caption(
    "Numerical values below remain the locked output of the local model and "
    "scenario engine. CIRCUIT supplies business context and references only."
)

circuit_client = get_circuit_client()
circuit_payload = build_scenario_payload(prompt, result)
circuit_fingerprint = payload_fingerprint(circuit_payload)

stored_fingerprint = st.session_state.get("circuit_explanation_fingerprint")
if stored_fingerprint and stored_fingerprint != circuit_fingerprint:
    st.session_state.pop("circuit_explanation", None)
    st.session_state.pop("circuit_explanation_fingerprint", None)
    st.info(
        "The scenario changed. Generate a new CIRCUIT explanation for the "
        "current values."
    )

if not circuit_client.is_configured:
    st.info(
        "CIRCUIT is not configured. Set `CIRCUIT_API_URL` and the required "
        "authentication environment variables, then restart Streamlit."
    )

if st.button(
    "Generate CIRCUIT explanation",
    type="primary",
    disabled=not circuit_client.is_configured,
    help=(
        "Sends only aggregate scenario metrics, attribution, diagnostics and "
        "warnings. Customer-level records are not sent."
    ),
):
    try:
        with st.spinner("Requesting grounded guidance from CIRCUIT ..."):
            circuit_explanation = circuit_client.explain(circuit_payload)
        # The normalized fields are sufficient for the UI. Do not retain the
        # full provider envelope in a cross-rerun Streamlit session.
        circuit_explanation.pop("raw_response", None)
        st.session_state["circuit_explanation"] = circuit_explanation
        st.session_state["circuit_explanation_fingerprint"] = circuit_fingerprint
    except CircuitError as exc:
        st.error(
            "CIRCUIT explanation is unavailable: {}. The numerical scenario "
            "results above are unaffected.".format(exc)
        )

circuit_explanation = None
if (
    st.session_state.get("circuit_explanation_fingerprint")
    == circuit_fingerprint
):
    circuit_explanation = st.session_state.get("circuit_explanation")

if circuit_explanation:
    tabs = st.tabs(
        [
            "Overview",
            "Growth",
            "Discounting",
            "Customer Value",
            "Ops Cost & Simplicity",
            "Sources",
        ]
    )

    with tabs[0]:
        summary = circuit_explanation.get("summary")
        if summary:
            st.markdown(summary)
        assumptions = circuit_explanation.get("assumptions", [])
        limitations = circuit_explanation.get("limitations", [])
        if assumptions:
            st.markdown("**Assumptions**")
            for assumption in assumptions:
                st.write("• {}".format(assumption))
        if limitations:
            st.markdown("**Limitations**")
            for limitation in limitations:
                st.write("• {}".format(limitation))

    with tabs[1]:
        render_lens_metrics(result, ["Bookings (TCV)"])
        render_circuit_lens(circuit_explanation, "growth")

    with tabs[2]:
        render_lens_metrics(result, ["Effective Discount"])
        render_circuit_lens(circuit_explanation, "discounting")

    with tabs[3]:
        render_lens_metrics(result, ["Customer Value", "Customers"])
        render_circuit_lens(circuit_explanation, "customer_value")

    with tabs[4]:
        st.metric("Numeric result", "Not available")
        st.caption(
            "The current data and models do not quantify operating cost or "
            "simplicity. CIRCUIT must not manufacture a value."
        )
        render_circuit_lens(circuit_explanation, "ops_cost_and_simplicity")

    with tabs[5]:
        references = circuit_explanation.get("references", [])
        if not references:
            st.info("CIRCUIT returned no supporting references.")
        for reference in references:
            title = reference.get("title") or reference.get("id") or "Source"
            details = []
            if reference.get("version"):
                details.append("version {}".format(reference["version"]))
            if reference.get("effective_date"):
                details.append("effective {}".format(reference["effective_date"]))
            if reference.get("page"):
                details.append("page/section {}".format(reference["page"]))
            url = reference.get("url")
            if url:
                st.markdown("- [{}]({})".format(title, url))
            else:
                st.markdown("- **{}**".format(title))
            if details:
                st.caption(" · ".join(details))
        if circuit_explanation.get("request_id"):
            st.caption(
                "CIRCUIT request ID: `{}`".format(
                    circuit_explanation["request_id"]
                )
            )

# --------------------------------------------------------------------------
# Baseline detail
# --------------------------------------------------------------------------
st.subheader("6. Baseline composition — {} (actuals)".format(baseline["quarter_label"]))

b = baseline
t1, t2, t3 = st.tabs(["Headline", "Cohort & rates", "Model-implied reference"])

with t1:
    c = st.columns(4)
    c[0].metric("Bookings TCV", fmt_usd(b["bookings_tcv"]))
    c[1].metric("List price", fmt_usd(b["list_price"]))
    c[2].metric("ACV", fmt_usd(b["acv"]))
    c[3].metric("Customers", "{:,}".format(b["customers"]))
    c = st.columns(4)
    c[0].metric("Effective discount", "{:.2%}".format(b["effective_discount_pct"]))
    c[1].metric("Customer value", fmt_usd(b["customer_value"]))
    c[2].metric("EA residual credit", fmt_usd(b["discount_residual_credit"]))
    c[3].metric("Total credit", fmt_usd(b["discount_total_credit"]))
    st.caption(
        "Effective discount = ((list − net) + EA residual credit) / list, taken "
        " "
        ""
    )

with t2:
    c = st.columns(4)
    c[0].metric("Renewal rate", "{:.2%}".format(b["renewal_rate"]))
    c[1].metric("Cross-sell rate", "{:.2%}".format(b["cross_sell_rate"]))
    c[2].metric("Attach rate", "{:.2%}".format(b["attach_rate"]))
    c[3].metric("QoQ growth", "{:+.2%}".format(b["qoq_growth_rate"]))
    c = st.columns(4)
    c[0].metric("Existing-customer TCV", fmt_usd(b["existing_customer_tcv"]))
    c[1].metric("New-customer TCV", fmt_usd(b["new_customer_tcv"]))
    c[2].metric("Renewed TCV", fmt_usd(b["renewed_tcv"]))
    c[3].metric("New customers", "{:,}".format(b["new_customers"]))
    c = st.columns(4)
    c[0].metric("Avg portfolios/customer", "{:.2f}".format(b["avg_portfolios_per_customer"]))
    c[1].metric("Avg products/customer", "{:.2f}".format(b["avg_products_per_customer"]))
    c[2].metric("TCV per extra BE", fmt_usd(b["tcv_per_additional_business_entity"]))
    c[3].metric("TCV per extra portfolio", fmt_usd(b["tcv_per_additional_portfolio"]))
    st.caption(
        "These are the measured quantities the levers act on. The two slopes are "
        "fitted on this quarter's customers and drive the cross-sell, attach and "
        "adoption levers."
    )

with t3:
    prop = engine.model_renewal_propensity(qid)
    growth = engine.model_expansion_growth(qid)
    c = st.columns(2)
    c[0].metric(
        "model_renewal: mean renewal propensity",
        "{:.2%}".format(prop) if prop is not None else "n/a",
    )
    c[1].metric(
        "model_expansion: forward {}-quarter growth ratio".format(
            C.RENEWAL_HORIZON_QUARTERS
        ),
        "{:.3f}".format(growth) if growth is not None else "n/a",
    )
    st.caption(
        "Reference values from the trained models. The scenario arithmetic uses "
        "the measured rates above; these show what the models expect, which is "
        "useful for sanity-checking how far a lever setting is from the trend."
    )

# --------------------------------------------------------------------------
# Trend
# --------------------------------------------------------------------------
st.subheader("7. EA 3.0 history and scenario position")

hist = engine.cache["quarters"]
qs = engine.available_quarters(include_forward=show_forward)
hdf = pd.DataFrame(
    [
        {
            "Quarter": hist[str(q)]["quarter_label"],
            "TCV": hist[str(q)]["bookings_tcv"],
            "Effective discount": hist[str(q)]["effective_discount_pct"],
            "Customer value": hist[str(q)]["customer_value"],
            "Customers": hist[str(q)]["customers"],
        }
        for q in qs
    ]
)

fig = go.Figure()
fig.add_trace(go.Bar(x=hdf["Quarter"], y=hdf["TCV"], name="Actual TCV",
                     marker_color="#8c959f"))
fig.add_trace(
    go.Scatter(
        x=[baseline["quarter_label"]],
        y=[result["metrics"][0]["scenario"]],
        mode="markers+text",
        name="Scenario TCV",
        marker=dict(size=16, color=ACCENT, symbol="diamond"),
        text=[fmt_usd(result["metrics"][0]["scenario"])],
        textposition="top center",
    )
)
fig.update_layout(height=380, margin=dict(t=20, b=20, l=10, r=10),
                  yaxis_title="USD", legend=dict(orientation="h", y=1.12))
st.plotly_chart(fig, use_container_width=True)

with st.expander("Quarterly actuals table"):
    show = hdf.copy()
    show["TCV"] = show["TCV"].map(fmt_usd)
    show["Effective discount"] = show["Effective discount"].map("{:.2%}".format)
    show["Customer value"] = show["Customer value"].map(fmt_usd)
    show["Customers"] = show["Customers"].map("{:,}".format)
    st.dataframe(show, use_container_width=True, hide_index=True)

# --------------------------------------------------------------------------
# Model performance
# --------------------------------------------------------------------------
tm = get_training_metrics()
if tm:
    st.subheader("8. Model performance")
    st.caption(
        "Time-based split: train ≤ {}, validate {}, test {}. Random K-fold is "
        "not used; it would leak future quarters into training.".format(
            C.quarter_label(C.TRAIN_MAX_QUARTER_ID),
            " / ".join(C.quarter_label(q) for q in C.VALID_QUARTER_IDS),
            " / ".join(C.quarter_label(q) for q in C.TEST_QUARTER_IDS),
        )
    )
    tabs = st.tabs(["TCV", "Discount", "Renewal", "Expansion"])
    for tab, key in zip(tabs, ["tcv", "discount", "renewal", "expansion"]):
        with tab:
            block = tm.get(key)
            if not block or "splits" not in block:
                st.info("Not trained yet, or skipped. Run 03_train_models.py.")
                continue
            srows = []
            for split, m in block["splits"].items():
                r = {"Split": split, "n": "{:,}".format(m.get("n", 0))}
                for mk in ("mae", "rmse", "mape_pct", "r2", "roc_auc",
                           "average_precision", "precision", "recall", "brier"):
                    if m.get(mk) is not None:
                        r[mk] = round(float(m[mk]), 4)
                srows.append(r)
            st.dataframe(pd.DataFrame(srows), use_container_width=True, hide_index=True)
            if block.get("test_aggregate"):
                ta = block["test_aggregate"]
                st.write(
                    "Test-window aggregate TCV: actual {} vs predicted {} "
                    "(**{:+.2f}%**)".format(
                        fmt_usd(ta["actual_tcv"]), fmt_usd(ta["predicted_tcv"]),
                        ta["error_pct"])
                )
            if block.get("test_weighted"):
                tw = block["test_weighted"]
                st.write(
                    "Test-window list-weighted discount: actual {:.2%} vs "
                    "predicted {:.2%} (**{:+.3f} pp**)".format(
                        tw["actual_weighted_discount"],
                        tw["predicted_weighted_discount"], tw["error_pp"])
                )
            if block.get("top_features"):
                st.markdown("**Top features (permutation importance)**")
                st.dataframe(
                    pd.DataFrame(block["top_features"]),
                    use_container_width=True, hide_index=True,
                )

# --------------------------------------------------------------------------
# Methodology
# --------------------------------------------------------------------------
with st.expander("Methodology and limitations"):
    st.markdown(
        """
**Scope.** `EA_CATEGORY = 'Enterprise Agreement 3.0'`, `SERVICE_FLG = 'N'`.
The discount source additionally excludes `BUYING_PROGRAM_NAME = 'EA3-Services'`
and is filtered to EA 3.0 before any figure is computed.

**How each lever is resolved.**

| Lever | Resolution |
| --- | --- |
| Discount % | `model_tcv` was trained with `DISCOUNT_RATE` as a feature, so shifting it produces a learned volume response. `model_discount` then supplies the effective-discount mix drift. |
| Renewal Rate | Scales the measured renewed-TCV component of the baseline quarter. |
| Cross-Sell Rate | Measured slope of customer TCV against distinct business entities. |
| Attach Rate | Measured slope of customer TCV against distinct portfolios. |
| Product Adoption | Same slope, applied to depth (portfolios per customer) rather than incidence. |
| Customer Expansion | Adds customers at the measured average new-customer TCV. |
| Growth Rate | Direct multiplier applied after the other levers compose. |

**Limitation worth stating plainly.** ..
        """
    )

st.caption(
    "Baseline cache: `{}` · Model repository: `{}`".format(
        C.F_BASELINE_CACHE, C.MODEL_DIR
    )
)
