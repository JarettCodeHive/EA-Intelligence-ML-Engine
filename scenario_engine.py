"""
scenario_engine.py
==================
Layer 5 - Scenario Processing Engine.
Layer 7 - Dynamic Lever Generation.

Responsibilities
----------------
1. Load the baseline cache and the four .pkl models.
2. Parse a free-text What-If prompt into lever values.
3. Decide which levers are relevant to that prompt (dynamic lever generation).
4. Translate lever values into model inputs, run the models, and return the
   projected business outcome.

How each lever is resolved - stated plainly
-------------------------------------------
Discount %           MODEL-DRIVEN. DISCOUNT_RATE is a trained feature of
                     model_tcv. The engine re-scores the baseline quarter's
                     grain rows with the rate shifted and takes the ratio of
                     predicted totals as the volume response. model_discount
                     then supplies the mix / scale drift in effective discount.

Renewal rate         MEASURED-BASE ARITHMETIC. Applied to the actual renewed
                     TCV component of the baseline quarter. model_renewal
                     supplies the model-implied propensity for reference and
                     for the suggested lever range.

Cross-sell rate      MEASURED-SLOPE ARITHMETIC. Uses the observed slope of
Attach rate          customer TCV against breadth (business entities /
Product adoption     portfolios) in the baseline quarter.

Growth rate          DIRECT. A top-line multiplier on the composed scenario.

Customer expansion   MEASURED-BASE ARITHMETIC. Adds customers at the measured
                     average TCV of a new customer in the baseline quarter.
                     model_expansion supplies the suggested default.

The EA 3.0 bookings history contains no price experiment, so only the discount
lever can carry a learned elasticity. The remaining levers are auditable
arithmetic on top of measured, model-informed baselines. This is a deliberate
design choice: inventing elasticities for the other levers would produce
confident numbers with no evidence behind them.
"""

from __future__ import annotations

import json
import pickle
import re
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

import config as C


# ==========================================================================
# Lever catalogue
# ==========================================================================
@dataclass
class LeverSpec:
    key: str
    label: str
    help: str
    unit: str                 # "pp" = percentage points, "pct" = relative %
    min_value: float
    max_value: float
    step: float
    default: float = 0.0
    resolution: str = "arithmetic"   # "model" | "arithmetic" | "direct"
    keywords: tuple = ()


LEVERS: Dict[str, LeverSpec] = {
    "discount_pct": LeverSpec(
        key="discount_pct",
        label="Discount Percentage (pp change)",
        help=(
            "Change in effective discount, in percentage points. Negative means "
            "discounting less. Routed through model_tcv, which was trained with "
            "DISCOUNT_RATE as a feature, so volume reacts."
        ),
        unit="pp", min_value=-15.0, max_value=15.0, step=0.25,
        resolution="model",
        keywords=("discount", "price", "pricing", "margin", "profitability",
                  "credit", "concession", "list price", "net price"),
    ),
    "renewal_rate": LeverSpec(
        key="renewal_rate",
        label="Renewal Rate (pp change)",
        help=(
            "Change in the share of prior-window subscriptions that book again, "
            "in percentage points. Scales the measured renewed-TCV component."
        ),
        unit="pp", min_value=-25.0, max_value=25.0, step=0.5,
        keywords=("renewal", "renew", "retention", "retain", "churn", "attrition",
                  "lapse", "re-sign", "resign"),
    ),
    "cross_sell_rate": LeverSpec(
        key="cross_sell_rate",
        label="Cross-Sell Rate (pp change)",
        help=(
            "Change in the share of customers buying across more than one business "
            "entity. Uplift uses the measured TCV slope per additional business entity."
        ),
        unit="pp", min_value=-20.0, max_value=25.0, step=0.5,
        keywords=("cross-sell", "cross sell", "crosssell", "xsell", "x-sell",
                  "multi-architecture", "business entity", "other products"),
    ),
    "attach_rate": LeverSpec(
        key="attach_rate",
        label="Attach Rate (pp change)",
        help=(
            "Change in the share of customers attaching more than one portfolio. "
            "Uplift uses the measured TCV slope per additional portfolio."
        ),
        unit="pp", min_value=-20.0, max_value=25.0, step=0.5,
        keywords=("attach", "bundle", "bundling", "add-on", "addon", "suite",
                  "portfolio attach"),
    ),
    "growth_rate": LeverSpec(
        key="growth_rate",
        label="Growth Rate (% change on TCV)",
        help=(
            "Direct top-line growth applied after all other levers compose. "
            "Use for market or demand assumptions not captured elsewhere."
        ),
        unit="pct", min_value=-30.0, max_value=40.0, step=0.5,
        resolution="direct",
        # "grow" / "grows" are deliberately absent: they are direction verbs
        # ("grow adoption by 7%"), not names for this lever. They live in
        # UP_WORDS instead.
        keywords=("growth", "growing", "market", "demand", "volume", "top line",
                  "topline", "uplift", "increase bookings", "expand revenue"),
    ),
    "customer_expansion_rate": LeverSpec(
        key="customer_expansion_rate",
        label="Customer Expansion Rate (% more customers)",
        help=(
            "Relative change in customer count. New customers are added at the "
            "measured average TCV of a new customer in the baseline quarter. "
            "Also changes the Customer Value denominator."
        ),
        unit="pct", min_value=-25.0, max_value=40.0, step=0.5,
        keywords=("customer expansion", "new customer", "new logo", "acquisition",
                  "acquire", "logo", "customer count", "customer base", "coverage"),
    ),
    "product_adoption_rate": LeverSpec(
        key="product_adoption_rate",
        label="Product Adoption Rate (% more portfolios/customer)",
        help=(
            "Relative change in average portfolios held per customer, i.e. depth "
            "rather than incidence. Overlaps with Attach Rate: attach moves how "
            "many customers hold more than one portfolio, adoption moves how many "
            "each holds. Moving both double-counts part of the uplift."
        ),
        unit="pct", min_value=-25.0, max_value=40.0, step=0.5,
        keywords=("adoption", "adopt", "consumption", "utilisation", "utilization",
                  "deploy", "deployment", "activate", "usage", "product adoption"),
    ),
}

LEVER_ORDER = list(LEVERS)


# ==========================================================================
# Prompt parsing
# ==========================================================================
# Phrasings understood, e.g.:
#   "increase discount by 5%"            -> discount_pct = +5
#   "reduce discount 2 points"           -> discount_pct = -2
#   "renewal rate up 3pp"                -> renewal_rate = +3
#   "what if growth is 10% and attach rate improves by 4%"
#   "drop discount to 75%"               -> absolute target, see below
#
# The prompt is first split into clauses, because a direction verb belongs to
# its own clause. Reading a window of characters around a keyword instead
# lets "and improve renewal" flip the sign of "reduce discount", which is how
# an earlier version of this parser turned "reduce discount by 2%" into +2.
UP_WORDS = r"(?:increase|increases|increased|increasing|raise|raised|raising|up|improve|improves|improved|improving|higher|boost|boosts|add|adds|gain|gains|lift|lifts|expand|expands|grow|grows|better|stronger)"
DOWN_WORDS = r"(?:decrease|decreases|decreased|decreasing|reduce|reduces|reduced|reducing|down|lower|lowers|lowering|drop|drops|dropping|cut|cuts|cutting|decline|declines|fall|falls|shrink|shrinks|worse|less|weaker)"
NUM = r"(-?\d+(?:\.\d+)?)"
PCT = r"(?:\s*(?:%|pct|percent|percentage|pp|pps|p\.p\.|point|points|bps|basis points))"

# Clause boundaries. A direction verb does not carry across one of these.
# The lookarounds keep punctuation inside a number from splitting a clause:
# without them "1.5pp" becomes "1" and "5pp", and "1,000" becomes "1" and "000".
CLAUSE_SPLIT = re.compile(
    r"\s+and\s+|\s+with\s+|\s+while\s+|\s+plus\s+|\s+but\s+|\s+also\s+"
    r"|(?<!\d)[.,;](?!\d)|[;]|\n"
)


def _keyword_window(prompt: str, spec: LeverSpec) -> List[tuple]:
    """Character spans where this lever's keywords appear."""
    spans = []
    low = prompt.lower()
    for kw in spec.keywords:
        for m in re.finditer(re.escape(kw), low):
            spans.append(m.span())
    return spans


def _direction(text: str) -> Optional[int]:
    """
    +1 / -1 / None from the wording in a clause.

    Direction words that sit inside a lever keyword are ignored: 'growth rate'
    names a lever, it is not an instruction to increase something.
    """
    low = text.lower()

    masked = list(low)
    for spec in LEVERS.values():
        for kw in spec.keywords:
            for m in re.finditer(re.escape(kw), low):
                for i in range(*m.span()):
                    masked[i] = " "
    masked_text = "".join(masked)

    up = re.search(UP_WORDS, masked_text)
    down = re.search(DOWN_WORDS, masked_text)
    if up and down:
        # Whichever appears first governs the clause.
        return 1 if up.start() < down.start() else -1
    if up:
        return 1
    if down:
        return -1
    return None


def _split_clauses(text: str) -> List[str]:
    parts = [p.strip() for p in CLAUSE_SPLIT.split(text) if p and p.strip()]
    return parts or [text.strip()]


def parse_prompt(prompt: str, baseline: Optional[dict] = None) -> dict:
    """
    Extract lever values from free text.

    Returns
    -------
    {
      "levers":     {lever_key: signed_value},
      "mentioned":  [lever_key, ...],      # levers the prompt refers to
      "notes":      [str, ...],            # what was and was not understood
    }

    Each clause is parsed independently. Within a clause, numbers are paired
    with lever keywords by proximity and direction comes from that clause's
    own verb. A clause with a number but no verb inherits the direction of the
    most recent clause that had one, which is what "increase cross-sell by 5%
    and attach by 4%" means in practice.
    """
    if not prompt or not prompt.strip():
        return {"levers": {}, "mentioned": [], "notes": ["Empty prompt."]}

    text = prompt.strip()
    low_full = text.lower()

    out: Dict[str, float] = {}
    mentioned: List[str] = []
    notes: List[str] = []
    last_direction: Optional[int] = None

    for clause in _split_clauses(text):
        low = clause.lower()

        # Levers named in this clause, in the order they appear.
        here: List[tuple] = []
        for key, spec in LEVERS.items():
            spans = _keyword_window(clause, spec)
            if spans:
                here.append((min(s for s, _ in spans), key, spans))
        here.sort()
        if not here:
            # Remember a bare verb so a later verb-less clause can inherit it.
            d = _direction(clause)
            if d is not None:
                last_direction = d
            continue

        # Numbers in this clause, preferring those carrying a percent unit.
        numbers = [
            (m.start(), m.end(), float(m.group(1)), m.group(0))
            for m in re.finditer(NUM + PCT, low)
        ]
        if not numbers:
            numbers = [
                (m.start(), m.end(), float(m.group(1)), m.group(0))
                for m in re.finditer(r"\b" + NUM + r"\b", low)
            ]

        direction = _direction(clause)
        if direction is None:
            direction = last_direction
        else:
            last_direction = direction

        used = set()

        # Pair levers with numbers globally by proximity, closest pair first.
        # Taking them in keyword order instead lets the leftmost lever claim a
        # number that clearly belongs to a later one, e.g. in
        # "grow adoption 7.5%" the number sits next to "adoption".
        pairs = []
        for _, key, spans in here:
            for i, (ns, ne, val, raw) in enumerate(numbers):
                dist = min(
                    (ns - ke) if ns >= ke else (ks - ne)
                    for ks, ke in spans
                )
                pairs.append((abs(dist), key, i, ns, ne, val, raw))
        pairs.sort()

        assigned: Dict[str, tuple] = {}
        for dist, key, i, ns, ne, val, raw in pairs:
            if key in assigned or i in used:
                continue
            assigned[key] = (ns, ne, val, raw)
            used.add(i)

        for _, key, spans in here:
            spec = LEVERS[key]
            if key not in mentioned:
                mentioned.append(key)

            if key not in assigned:
                notes.append(
                    "'{}' mentioned but no number found in that clause; "
                    "lever exposed at 0.".format(spec.label)
                )
                continue

            ns, ne, val, raw = assigned[key]

            signed = val if direction is None else abs(val) * direction

            # "basis points" -> percentage points
            tail = low[ne: ne + 20]
            if "bps" in raw.lower() or "bps" in tail or "basis point" in tail:
                signed = signed / 100.0

            signed = float(np.clip(signed, spec.min_value, spec.max_value))
            out[key] = signed
            notes.append(
                "\"{}\" -> {} {:+.2f} {}".format(
                    clause.strip(), spec.label, signed, spec.unit
                )
            )

    # Absolute-target phrasing: "discount to 75%" when a baseline is available.
    if baseline:
        m = re.search(r"discount[^.]{0,40}?\bto\b\s*" + NUM + PCT, low_full)
        if m:
            target = float(m.group(1)) / 100.0
            delta_pp = (target - baseline["effective_discount_pct"]) * 100.0
            delta_pp = float(np.clip(delta_pp, LEVERS["discount_pct"].min_value,
                                     LEVERS["discount_pct"].max_value))
            out["discount_pct"] = delta_pp
            if "discount_pct" not in mentioned:
                mentioned.append("discount_pct")
            notes.append(
                "Absolute target read: discount to {:.1%} = {:+.2f} pp from baseline "
                "{:.2%}.".format(target, delta_pp, baseline["effective_discount_pct"])
            )

    if not mentioned:
        notes.append(
            "No lever keywords recognised. All levers exposed so you can set them manually."
        )

    return {"levers": out, "mentioned": mentioned, "notes": notes}


def relevant_levers(parsed: dict) -> List[str]:
    """
    Dynamic lever generation: which controls the UI should render.

    Levers the prompt names come first. Anything the prompt does not name is
    still returned so the user can explore, but the UI renders it collapsed.
    """
    mentioned = [k for k in LEVER_ORDER if k in parsed.get("mentioned", [])]
    if not mentioned:
        return list(LEVER_ORDER)
    rest = [k for k in LEVER_ORDER if k not in mentioned]
    return mentioned + rest


# ==========================================================================
# Model / baseline loading
# ==========================================================================
def _load_pickle(path):
    if not path.exists():
        return None
    try:
        with open(path, "rb") as fh:
            return pickle.load(fh)
    except Exception as exc:
        print("WARNING: could not load {}: {}".format(path, exc))
        return None


class ScenarioEngine:
    """Baselines, models and lever mathematics for EA 3.0 what-if analysis."""

    def __init__(self, load_models: bool = True):
        if not C.F_BASELINE_CACHE.exists():
            raise SystemExit(
                "Missing {}.\nRun: python 01_extract_data.py && "
                "python 02_feature_engineering.py".format(C.F_BASELINE_CACHE)
            )
        with open(C.F_BASELINE_CACHE, "r", encoding="utf-8") as fh:
            self.cache = json.load(fh)

        self.models = {}
        self.model_status = {}
        if load_models:
            for name, path in (
                ("tcv", C.M_TCV),
                ("discount", C.M_DISCOUNT),
                ("renewal", C.M_RENEWAL),
                ("expansion", C.M_EXPANSION),
            ):
                obj = _load_pickle(path)
                self.models[name] = obj
                self.model_status[name] = (
                    "loaded v{}".format(obj.get("version", "?")) if obj else "missing"
                )

        self._feat_tcv = None
        self._feat_discount = None
        self._feat_renewal = None
        self._feat_expansion = None

    # ---- data accessors (lazy, so the app starts fast) -------------------
    def feat_tcv(self) -> Optional[pd.DataFrame]:
        if self._feat_tcv is None and C.F_FEAT_TCV.exists():
            self._feat_tcv = pd.read_parquet(C.F_FEAT_TCV)
        return self._feat_tcv

    def feat_discount(self) -> Optional[pd.DataFrame]:
        if self._feat_discount is None and C.F_FEAT_DISCOUNT.exists():
            self._feat_discount = pd.read_parquet(C.F_FEAT_DISCOUNT)
        return self._feat_discount

    def feat_renewal(self) -> Optional[pd.DataFrame]:
        if self._feat_renewal is None and C.F_FEAT_RENEWAL.exists():
            self._feat_renewal = pd.read_parquet(C.F_FEAT_RENEWAL)
        return self._feat_renewal

    def feat_expansion(self) -> Optional[pd.DataFrame]:
        if self._feat_expansion is None and C.F_FEAT_EXPANSION.exists():
            self._feat_expansion = pd.read_parquet(C.F_FEAT_EXPANSION)
        return self._feat_expansion

    # ---- quarters --------------------------------------------------------
    def available_quarters(self, include_forward: bool = False) -> List[int]:
        qs = sorted(int(k) for k in self.cache["quarters"])
        if not include_forward:
            qs = [q for q in qs if not self.cache["quarters"][str(q)]["is_forward_quarter"]]
        return qs

    def default_quarter(self) -> int:
        qs = self.available_quarters()
        want = C.DEFAULT_BASELINE_QUARTER_ID
        return want if want in qs else (qs[-1] if qs else want)

    def baseline(self, fiscal_quarter_id: int) -> dict:
        key = str(int(fiscal_quarter_id))
        if key not in self.cache["quarters"]:
            raise KeyError("No baseline for quarter {}".format(fiscal_quarter_id))
        return self.cache["quarters"][key]

    # ---- model-informed reference values --------------------------------
    def model_renewal_propensity(self, qid: int) -> Optional[float]:
        """Mean predicted renewal probability for the quarter's subscriptions."""
        m = self.models.get("renewal")
        df = self.feat_renewal()
        if not m or df is None:
            return None
        part = df[df["FISCAL_QUARTER_ID"] == int(qid)]
        if part.empty:
            return None
        cols = m["numeric_features"] + m["categorical_features"]
        try:
            return float(m["pipeline"].predict_proba(part[cols])[:, 1].mean())
        except Exception:
            return None

    def model_expansion_growth(self, qid: int) -> Optional[float]:
        """TCV-weighted predicted forward growth ratio for the quarter."""
        m = self.models.get("expansion")
        df = self.feat_expansion()
        if not m or df is None:
            return None
        part = df[df["FISCAL_QUARTER_ID"] == int(qid)]
        if part.empty:
            return None
        cols = m["numeric_features"] + m["categorical_features"]
        try:
            pred = m["pipeline"].predict(part[cols])
            w = part["BOOKINGS_NET_PRICE_USD_AMT"].to_numpy(dtype="float64")
            return float(np.average(pred, weights=w)) if w.sum() else float(pred.mean())
        except Exception:
            return None

    # ---- discount lever: learned volume response ------------------------
    def discount_volume_multiplier(self, qid: int, delta_pp: float) -> dict:
        """
        Re-score the baseline quarter's TCV grain rows with DISCOUNT_RATE shifted
        by delta_pp percentage points and return the ratio of predicted totals.

        Falls back to 1.0 (no volume response) when the model or features are
        unavailable, and says so in the returned dict.
        """
        result = {"multiplier": 1.0, "source": "unavailable", "detail": ""}
        if abs(delta_pp) < 1e-9:
            result.update(multiplier=1.0, source="no change")
            return result

        m = self.models.get("tcv")
        df = self.feat_tcv()
        if not m or df is None:
            result["detail"] = "model_tcv.pkl or features_tcv.parquet not available"
            return result

        part = df[(df["FISCAL_QUARTER_ID"] == int(qid)) & (df["IS_MODEL_ROW"] == 1)]
        if part.empty:
            result["detail"] = "no trainable rows in baseline quarter"
            return result

        cols = m["numeric_features"] + m["categorical_features"]
        base = part[cols].copy()
        shifted = base.copy()
        shifted["DISCOUNT_RATE"] = (
            shifted["DISCOUNT_RATE"] + delta_pp / 100.0
        ).clip(-1.0, 1.0)

        try:
            p_base = np.expm1(m["pipeline"].predict(base))
            p_shift = np.expm1(m["pipeline"].predict(shifted))
        except Exception as exc:
            result["detail"] = "prediction failed: {}".format(exc)
            return result

        s_base, s_shift = float(p_base.sum()), float(p_shift.sum())
        if s_base <= 0:
            result["detail"] = "baseline prediction sum is not positive"
            return result

        mult = s_shift / s_base
        # Guard against an extrapolated blow-up outside the observed range.
        mult = float(np.clip(mult, 0.5, 1.8))
        result.update(
            multiplier=mult,
            source="model_tcv v{}".format(m.get("version", "?")),
            detail=(
                "{:,} grain rows re-scored; predicted TCV {:,.0f} -> {:,.0f} "
                "({:+.2%})".format(len(part), s_base, s_shift, mult - 1.0)
            ),
        )
        return result

    def discount_mix_drift(self, qid: int, volume_multiplier: float) -> dict:
        """
        Effective-discount drift implied by model_discount when booked volume
        changes. Scales the net/list features by the volume multiplier and
        re-predicts the list-weighted effective discount.
        """
        result = {"drift_pp": 0.0, "source": "unavailable", "detail": ""}
        if abs(volume_multiplier - 1.0) < 1e-9:
            result.update(source="no change")
            return result

        m = self.models.get("discount")
        df = self.feat_discount()
        if not m or df is None:
            result["detail"] = "model_discount.pkl or features_discount.parquet missing"
            return result

        part = df[
            (df["FISCAL_QUARTER_ID"] == int(qid))
            & (df["EA_CATEGORY"] == C.EA3_CATEGORY)
        ]
        if part.empty:
            result["detail"] = "no EA3 discount-grain rows in baseline quarter"
            return result

        cols = m["numeric_features"] + m["categorical_features"]
        base = part[cols].copy()
        shifted = base.copy()
        # Volume moves net bookings; list price is held, which is what a pure
        # discount change implies.
        shifted["LOG_NET_PRICE"] = np.log1p(
            np.expm1(shifted["LOG_NET_PRICE"].clip(lower=0)) * volume_multiplier
        )

        w = part["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"].to_numpy(dtype="float64")
        if w.sum() <= 0:
            result["detail"] = "zero list price weight"
            return result

        try:
            p_base = float(np.average(m["pipeline"].predict(base), weights=w))
            p_shift = float(np.average(m["pipeline"].predict(shifted), weights=w))
        except Exception as exc:
            result["detail"] = "prediction failed: {}".format(exc)
            return result

        drift = float(np.clip((p_shift - p_base) * 100.0, -5.0, 5.0))
        result.update(
            drift_pp=drift,
            source="model_discount v{}".format(m.get("version", "?")),
            detail=(
                "list-weighted predicted discount {:.3%} -> {:.3%} "
                "({:+.3f} pp)".format(p_base, p_shift, drift)
            ),
        )
        return result

    # ---- the scenario calculation ---------------------------------------
    def run_scenario(self, fiscal_quarter_id: int, levers: Dict[str, float]) -> dict:
        """
        Apply levers to the baseline quarter and return baseline / scenario /
        absolute impact / percentage impact for each metric, plus a full
        attribution of where each dollar of change came from.
        """
        b = self.baseline(fiscal_quarter_id)
        lv = {k: float(levers.get(k, 0.0) or 0.0) for k in LEVER_ORDER}

        tcv_base = b["bookings_tcv"]
        disc_base = b["effective_discount_pct"]
        customers_base = b["customers"]
        custval_base = b["customer_value"]

        attribution: List[dict] = []
        diagnostics: Dict[str, dict] = {}

        # --- 1. Discount lever: learned volume response ------------------
        dv = self.discount_volume_multiplier(fiscal_quarter_id, lv["discount_pct"])
        diagnostics["discount_volume"] = dv
        tcv_after_discount = tcv_base * dv["multiplier"]
        if abs(tcv_after_discount - tcv_base) > 0.5:
            attribution.append({
                "lever": LEVERS["discount_pct"].label,
                "resolution": "model_tcv (learned)",
                "delta_tcv": tcv_after_discount - tcv_base,
                "detail": dv["detail"],
            })

        # --- 2. Renewal rate --------------------------------------------
        delta_renewal = 0.0
        if abs(lv["renewal_rate"]) > 1e-9:
            r0 = b["renewal_rate"]
            renewed_tcv = b["renewed_tcv"]
            r1 = max(0.0, min(1.0, r0 + lv["renewal_rate"] / 100.0))
            if r0 > 1e-6:
                delta_renewal = renewed_tcv * (r1 / r0 - 1.0)
                detail = (
                    "renewed TCV {:,.0f} scaled by rate {:.2%} -> {:.2%}".format(
                        renewed_tcv, r0, r1)
                )
            else:
                detail = "baseline renewal rate is zero; lever cannot scale it"
            attribution.append({
                "lever": LEVERS["renewal_rate"].label,
                "resolution": "measured renewed-TCV component",
                "delta_tcv": delta_renewal,
                "detail": detail,
            })

        # --- 3. Cross-sell rate -----------------------------------------
        delta_cross = 0.0
        if abs(lv["cross_sell_rate"]) > 1e-9:
            slope = b["tcv_per_additional_business_entity"]
            moved = customers_base * (lv["cross_sell_rate"] / 100.0)
            delta_cross = moved * slope
            attribution.append({
                "lever": LEVERS["cross_sell_rate"].label,
                "resolution": "measured TCV slope per business entity",
                "delta_tcv": delta_cross,
                "detail": (
                    "{:,.0f} customers x {:,.0f} USD per additional business entity "
                    "(baseline cross-sell rate {:.2%})".format(
                        moved, slope, b["cross_sell_rate"])
                ),
            })

        # --- 4. Attach rate ---------------------------------------------
        delta_attach = 0.0
        if abs(lv["attach_rate"]) > 1e-9:
            slope = b["tcv_per_additional_portfolio"]
            moved = customers_base * (lv["attach_rate"] / 100.0)
            delta_attach = moved * slope
            attribution.append({
                "lever": LEVERS["attach_rate"].label,
                "resolution": "measured TCV slope per portfolio",
                "delta_tcv": delta_attach,
                "detail": (
                    "{:,.0f} customers x {:,.0f} USD per additional portfolio "
                    "(baseline attach rate {:.2%})".format(
                        moved, slope, b["attach_rate"])
                ),
            })

        # --- 5. Product adoption (depth, not incidence) ------------------
        delta_adoption = 0.0
        if abs(lv["product_adoption_rate"]) > 1e-9:
            slope = b["tcv_per_additional_portfolio"]
            extra_per_customer = (
                b["avg_portfolios_per_customer"] * lv["product_adoption_rate"] / 100.0
            )
            delta_adoption = customers_base * extra_per_customer * slope
            attribution.append({
                "lever": LEVERS["product_adoption_rate"].label,
                "resolution": "measured TCV slope per portfolio (depth)",
                "delta_tcv": delta_adoption,
                "detail": (
                    "avg portfolios/customer {:.2f} -> {:.2f}, {:,.0f} customers".format(
                        b["avg_portfolios_per_customer"],
                        b["avg_portfolios_per_customer"] + extra_per_customer,
                        customers_base)
                ),
            })

        # --- 6. Customer expansion --------------------------------------
        delta_expansion = 0.0
        customers_scenario = float(customers_base)
        if abs(lv["customer_expansion_rate"]) > 1e-9:
            added = customers_base * (lv["customer_expansion_rate"] / 100.0)
            per_new = b["avg_tcv_per_new_customer"]
            # If the quarter booked no new customers, fall back to the overall
            # average so the lever is not silently inert.
            basis = "avg new-customer TCV"
            if per_new <= 0:
                per_new = custval_base
                basis = "avg customer TCV (no new-customer basis in this quarter)"
            delta_expansion = added * per_new
            customers_scenario = customers_base + added
            attribution.append({
                "lever": LEVERS["customer_expansion_rate"].label,
                "resolution": basis,
                "delta_tcv": delta_expansion,
                "detail": (
                    "{:+,.0f} customers at {:,.0f} USD each; customer count "
                    "{:,} -> {:,.0f}".format(
                        added, per_new, customers_base, customers_scenario)
                ),
            })

        # --- compose ------------------------------------------------------
        tcv_before_growth = (
            tcv_after_discount
            + delta_renewal
            + delta_cross
            + delta_attach
            + delta_adoption
            + delta_expansion
        )

        # --- 7. Growth rate (applied last, to the composed total) --------
        growth_mult = 1.0 + lv["growth_rate"] / 100.0
        tcv_scenario = tcv_before_growth * growth_mult
        if abs(growth_mult - 1.0) > 1e-9:
            attribution.append({
                "lever": LEVERS["growth_rate"].label,
                "resolution": "direct multiplier on composed total",
                "delta_tcv": tcv_scenario - tcv_before_growth,
                "detail": "composed TCV x {:.4f}".format(growth_mult),
            })

        # --- effective discount ------------------------------------------
        # The headline figure is the baseline plus exactly what the user set.
        # model_discount's mix / scale drift is reported alongside rather than
        # folded in: letting a second-order effect move the headline means the
        # dashboard disagrees with the lever the user just moved, which reads
        # as a bug even when the arithmetic is right.
        total_volume_mult = (
            tcv_scenario / tcv_base if abs(tcv_base) > 1e-9 else 1.0
        )
        drift = self.discount_mix_drift(fiscal_quarter_id, total_volume_mult)
        diagnostics["discount_drift"] = drift

        disc_scenario = float(
            np.clip(disc_base + lv["discount_pct"] / 100.0, 0.0, 0.99)
        )
        disc_with_drift = float(
            np.clip(disc_scenario + drift["drift_pp"] / 100.0, 0.0, 0.99)
        )

        # --- customer value ----------------------------------------------
        custval_scenario = (
            tcv_scenario / customers_scenario if customers_scenario else 0.0
        )

        def block(name, base_v, scen_v, fmt):
            abs_imp = scen_v - base_v
            pct_imp = (abs_imp / base_v * 100.0) if abs(base_v) > 1e-12 else None
            return {
                "metric": name,
                "format": fmt,
                "baseline": base_v,
                "scenario": scen_v,
                "absolute_impact": abs_imp,
                "pct_impact": pct_imp,
            }

        metrics = [
            block("Bookings (TCV)", tcv_base, tcv_scenario, "usd"),
            block("Profitability (Effective Discount %)", disc_base, disc_scenario, "ratio"),
            block("Customer Value", custval_base, custval_scenario, "usd"),
            block("Customers", float(customers_base), customers_scenario, "count"),
        ]

        warnings: List[str] = []
        if abs(lv["attach_rate"]) > 1e-9 and abs(lv["product_adoption_rate"]) > 1e-9:
            warnings.append(
                "Attach Rate and Product Adoption Rate both move portfolio breadth. "
                "Setting both double-counts part of the uplift."
            )
        if dv["source"] == "unavailable" and abs(lv["discount_pct"]) > 1e-9:
            warnings.append(
                "Discount lever applied to the discount metric only: {}. "
                "No volume response was modelled.".format(dv["detail"])
            )
        if b["is_forward_quarter"]:
            warnings.append(
                "{} is a forward / partial booking quarter. The baseline is not a "
                "complete actual.".format(b["quarter_label"])
            )

        return {
            "fiscal_quarter_id": int(fiscal_quarter_id),
            "quarter_label": b["quarter_label"],
            "levers": lv,
            "metrics": metrics,
            "attribution": attribution,
            "diagnostics": diagnostics,
            "warnings": warnings,
            "baseline_detail": b,
            "model_status": self.model_status,
            # Informational: effective discount including model_discount's
            # mix / scale drift. Not the headline figure.
            "discount_with_mix_drift": disc_with_drift,
            "discount_mix_drift_pp": drift["drift_pp"],
        }

    # ---- one-call convenience for the UI --------------------------------
    def process_prompt(
        self,
        prompt: str,
        fiscal_quarter_id: Optional[int] = None,
        lever_overrides: Optional[Dict[str, float]] = None,
    ) -> dict:
        """Parse a prompt, merge any UI overrides, and run the scenario."""
        qid = int(fiscal_quarter_id or self.default_quarter())
        base = self.baseline(qid)
        parsed = parse_prompt(prompt, base)
        levers = dict(parsed["levers"])
        if lever_overrides:
            levers.update({k: v for k, v in lever_overrides.items() if v is not None})
        result = self.run_scenario(qid, levers)
        result["parsed"] = parsed
        result["relevant_levers"] = relevant_levers(parsed)
        return result


# ==========================================================================
# CLI smoke test
# ==========================================================================
def _fmt(metric: dict) -> str:
    f = metric["format"]
    if f == "usd":
        b, s, a = (
            "{:,.0f}".format(metric["baseline"]),
            "{:,.0f}".format(metric["scenario"]),
            "{:+,.0f}".format(metric["absolute_impact"]),
        )
    elif f == "ratio":
        b, s, a = (
            "{:.2%}".format(metric["baseline"]),
            "{:.2%}".format(metric["scenario"]),
            "{:+.2f} pp".format(metric["absolute_impact"] * 100),
        )
    else:
        b, s, a = (
            "{:,.0f}".format(metric["baseline"]),
            "{:,.0f}".format(metric["scenario"]),
            "{:+,.0f}".format(metric["absolute_impact"]),
        )
    p = (
        "{:+.2f}%".format(metric["pct_impact"])
        if metric["pct_impact"] is not None
        else "n/a"
    )
    return "{:<42} {:>20} {:>20} {:>18} {:>10}".format(metric["metric"], b, s, a, p)


if __name__ == "__main__":
    import sys

    eng = ScenarioEngine()
    qid = eng.default_quarter()
    prompt = " ".join(sys.argv[1:]) or (
        "What if we reduce discount by 2% and improve renewal rate by 3 points "
        "with 5% customer expansion?"
    )

    print("Baseline quarter : {} ({})".format(C.quarter_label(qid), qid))
    print("Models           : {}".format(eng.model_status))
    print("Prompt           : {}\n".format(prompt))

    res = eng.process_prompt(prompt, qid)

    print("Parsed:")
    for n in res["parsed"]["notes"]:
        print("  - {}".format(n))

    print("\n{:<42} {:>20} {:>20} {:>18} {:>10}".format(
        "METRIC", "BASELINE", "SCENARIO", "ABS IMPACT", "% IMPACT"))
    print("-" * 114)
    for m in res["metrics"]:
        print(_fmt(m))

    print("\nAttribution:")
    for a in res["attribution"]:
        print("  {:<48} {:>18,.0f}   [{}]".format(
            a["lever"], a["delta_tcv"], a["resolution"]))
        print("      {}".format(a["detail"]))

    if res["warnings"]:
        print("\nWarnings:")
        for w in res["warnings"]:
            print("  ! {}".format(w))
