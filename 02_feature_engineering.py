"""
02_feature_engineering.py
=========================
Layer 2 - Feature Engineering & Data Preparation.

Reads the Parquet extracts, builds one model-ready feature table per model, and
pre-computes the per-quarter baseline cache that the Streamlit app loads at
startup.

Outputs
-------
features_tcv.parquet        Bookings TCV regression
features_discount.parquet   Effective Discount regression
features_renewal.parquet    Renewal / retention classification
features_expansion.parquet  Customer expansion regression
baseline_cache.json         Per-quarter actuals + cohort decomposition

Run:
    python 02_feature_engineering.py
"""

from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

import config as C

pd.options.mode.chained_assignment = None


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def load(path, label):
    if not path.exists():
        raise SystemExit(
            "Missing {}. Run 01_extract_data.py first.".format(path)
        )
    df = pd.read_parquet(path)
    print("Loaded {:<20} {:>9,} rows".format(label, len(df)))
    return df


def safe_ratio(num, den):
    """Element-wise ratio that yields NaN rather than inf on a zero divisor."""
    num = np.asarray(num, dtype="float64")
    den = np.asarray(den, dtype="float64")
    out = np.full(num.shape, np.nan, dtype="float64")
    mask = den != 0
    np.divide(num, den, out=out, where=mask)
    return out


def scalar_ratio(num: float, den: float) -> float:
    return float(num) / float(den) if den else 0.0


# ==========================================================================
# 1. Bookings TCV features
# ==========================================================================
TCV_CATEGORICALS = [
    "REGION",
    "GEO_NAME",
    "OPERATING_THEATER_NAME",
    "BUSINESS_ENTITY_DESCR",
    "SUB_BUSINESS_ENTITY_DESCR",
    "PORTFOLIO_NAME",
    "SUITE_NAME",
    "PID_MAPPING_LOGIC_CODE",
    "BUYING_PROGRAM_NAME",
    "EA_COMMITMENT_TYPE",
    "DV_ROUTE_TO_MARKET_CD",
    "BILLING_MODEL_NAME",
]

TCV_NUMERICS = [
    "QUARTER_IDX",
    "FISCAL_QUARTER_NUM",
    "DISCOUNT_RATE",            # the lever-sensitive feature
    "LOG_LIST_PRICE",
    "ORDER_QUANTITY",
    "AVG_CONTRACT_DURATION",
    "DISTINCT_PRODUCTS",
    "DISTINCT_DEALS",
    "DISTINCT_SUBSCRIPTIONS",
    "LINE_COUNT",
    "CUST_PRIOR_TCV_LOG",
    "CUST_PRIOR_BREADTH",
    "CUST_TENURE_QUARTERS",
    "CUST_IS_NEW",
]

TCV_TARGET = "TARGET_LOG_TCV"


def build_tcv_features(bookings: pd.DataFrame, customer: pd.DataFrame) -> pd.DataFrame:
    print("\n[1/4] Bookings TCV features")
    df = bookings.copy()

    # Line-level discount rate on list price. This is what the Discount %
    # lever perturbs, which is how the model produces a volume response.
    df["DISCOUNT_RATE"] = safe_ratio(
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"] - df["BOOKINGS_NET_PRICE_USD_AMT"],
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"],
    )
    df["DISCOUNT_RATE"] = df["DISCOUNT_RATE"].clip(-1.0, 1.0)

    df["LOG_LIST_PRICE"] = np.log1p(
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"].clip(lower=0)
    )

    # Customer history lags, built from the customer panel so that a
    # customer's prior-quarter behaviour is available at every grain row.
    cust = customer[
        ["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX",
         "BOOKINGS_NET_PRICE_USD_AMT", "DISTINCT_PORTFOLIOS"]
    ].copy()
    cust = cust.sort_values(["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"])
    grp = cust.groupby("CAV_END_CUSTOMER_BU_ID", sort=False)
    cust["CUST_PRIOR_TCV"] = grp["BOOKINGS_NET_PRICE_USD_AMT"].shift(1)
    cust["CUST_PRIOR_BREADTH"] = grp["DISTINCT_PORTFOLIOS"].shift(1)
    cust["CUST_FIRST_IDX"] = grp["QUARTER_IDX"].transform("min")
    cust["CUST_TENURE_QUARTERS"] = cust["QUARTER_IDX"] - cust["CUST_FIRST_IDX"]
    cust["CUST_IS_NEW"] = (cust["CUST_TENURE_QUARTERS"] == 0).astype("int8")

    df = df.merge(
        cust[
            ["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX", "CUST_PRIOR_TCV",
             "CUST_PRIOR_BREADTH", "CUST_TENURE_QUARTERS", "CUST_IS_NEW"]
        ],
        on=["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"],
        how="left",
    )

    df["CUST_PRIOR_TCV_LOG"] = np.log1p(df["CUST_PRIOR_TCV"].fillna(0).clip(lower=0))
    df["CUST_PRIOR_BREADTH"] = df["CUST_PRIOR_BREADTH"].fillna(0)
    df["CUST_TENURE_QUARTERS"] = df["CUST_TENURE_QUARTERS"].fillna(0)
    df["CUST_IS_NEW"] = df["CUST_IS_NEW"].fillna(1)

    # Target. Negative bookings (credits / cancellations) are real but cannot
    # go through log1p, so the model is trained on positive-booking rows and
    # the negative tail is carried through the baseline as an actual.
    df["TARGET_TCV"] = df["BOOKINGS_NET_PRICE_USD_AMT"]
    model_rows = df["TARGET_TCV"] > 0
    df["IS_MODEL_ROW"] = model_rows.astype("int8")
    df[TCV_TARGET] = np.where(model_rows, np.log1p(df["TARGET_TCV"].clip(lower=0)), np.nan)

    for col in TCV_NUMERICS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in TCV_CATEGORICALS:
        df[col] = df[col].astype(str).fillna("UNKNOWN")

    keep = (
        ["FISCAL_QUARTER_ID", "QUARTER_LABEL", "CAV_END_CUSTOMER_BU_ID",
         "TARGET_TCV", TCV_TARGET, "IS_MODEL_ROW",
         "ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT", "BOOKINGS_NET_PRICE_USD_AMT",
         "ANNUALIZED_NET_PRICE_USD_AMT", "TOTAL_CREDIT_USD_AMT"]
        + TCV_CATEGORICALS + TCV_NUMERICS
    )
    out = df[keep]
    print("  {:,} rows, {:,} trainable (positive bookings)".format(
        len(out), int(out["IS_MODEL_ROW"].sum())))
    return out


# ==========================================================================
# 2. Effective Discount features
# ==========================================================================
DISCOUNT_CATEGORICALS = [
    "EA_CATEGORY",
    "REGION",
    "BUSINESS_ENTITY_DESCR",
    "SUB_BUSINESS_ENTITY_DESCR",
    "PID_MAPPING_LOGIC_CODE",
    "PORTFOLIO_NAME",
    "SUITE_NAME",
]

DISCOUNT_NUMERICS = [
    "QUARTER_IDX",
    "FISCAL_QUARTER_NUM",
    "LOG_LIST_PRICE",
    "LOG_NET_PRICE",
    "RESIDUAL_CREDIT_RATE",
    "TOTAL_CREDIT_RATE",
]

DISCOUNT_TARGET = "TARGET_EFF_DISCOUNT"


def build_discount_features(discount: pd.DataFrame) -> pd.DataFrame:
    """
    Target is the client-supplied effective discount formula applied at the
    client-supplied grain:

        ((LIST - NET) + EA_RESIDUAL_CREDIT) / LIST
    """
    print("\n[2/4] Effective Discount features")
    df = discount.copy()

    list_amt = df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"]
    df[DISCOUNT_TARGET] = safe_ratio(
        (list_amt - df["BOOKINGS_NET_PRICE_USD_AMT"]) + df["EA_RESIDUAL_CREDIT"],
        list_amt,
    )

    df["LOG_LIST_PRICE"] = np.log1p(list_amt.clip(lower=0))
    df["LOG_NET_PRICE"] = np.log1p(df["BOOKINGS_NET_PRICE_USD_AMT"].clip(lower=0))
    df["RESIDUAL_CREDIT_RATE"] = safe_ratio(df["EA_RESIDUAL_CREDIT"], list_amt)
    df["TOTAL_CREDIT_RATE"] = safe_ratio(df["TOTAL_CREDIT_USD_AMT"], list_amt)

    # Drop rows with no list price: the ratio is undefined, not zero.
    before = len(df)
    df = df[(list_amt > 0) & df[DISCOUNT_TARGET].notna()]
    print("  dropped {:,} rows with zero/absent list price".format(before - len(df)))

    # Keep the target in a plausible band; beyond this is a data artefact that
    # would dominate the loss function.
    df = df[(df[DISCOUNT_TARGET] >= -0.5) & (df[DISCOUNT_TARGET] <= 1.5)]

    for col in DISCOUNT_NUMERICS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in DISCOUNT_CATEGORICALS:
        df[col] = df[col].astype(str).fillna("UNKNOWN")

    keep = (
        ["FISCAL_QUARTER_ID", "QUARTER_LABEL", DISCOUNT_TARGET,
         "ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT", "BOOKINGS_NET_PRICE_USD_AMT",
         "EA_RESIDUAL_CREDIT", "TOTAL_CREDIT_USD_AMT"]
        + DISCOUNT_CATEGORICALS + DISCOUNT_NUMERICS
    )
    out = df[keep]
    print("  {:,} rows retained".format(len(out)))
    return out


# ==========================================================================
# 3. Renewal / retention features
# ==========================================================================
RENEWAL_CATEGORICALS = [
    "REGION",
    "BUSINESS_ENTITY_DESCR",
    "PORTFOLIO_NAME",
    "EA_COMMITMENT_TYPE",
    "DV_ROUTE_TO_MARKET_CD",
]

RENEWAL_NUMERICS = [
    "QUARTER_IDX",
    "FISCAL_QUARTER_NUM",
    "LOG_NET_PRICE",
    "DISCOUNT_RATE",
    "AVG_CONTRACT_DURATION",
    "DISTINCT_PRODUCTS",
    "DISTINCT_BUSINESS_ENTITIES",
    "SUB_TENURE_QUARTERS",
    "SUB_PRIOR_QUARTERS_ACTIVE",
    "CUST_SUBSCRIPTION_COUNT",
    "TERM_MONTHS_REMAINING",
]

RENEWAL_TARGET = "TARGET_RENEWED"


def build_renewal_features(subs: pd.DataFrame) -> pd.DataFrame:
    """
    One observation per subscription per quarter.  Target = 1 if the same
    SUBSCRIPTION_REFERENCE_ID books again within RENEWAL_HORIZON_QUARTERS.

    Observations whose horizon extends past the end of the data are dropped:
    a subscription cannot be labelled 'not renewed' simply because the future
    has not been observed yet.
    """
    print("\n[3/4] Renewal / retention features")
    df = subs.copy().sort_values(["SUBSCRIPTION_REFERENCE_ID", "QUARTER_IDX"])

    df["DISCOUNT_RATE"] = safe_ratio(
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"] - df["BOOKINGS_NET_PRICE_USD_AMT"],
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"],
    )
    df["DISCOUNT_RATE"] = pd.Series(df["DISCOUNT_RATE"]).clip(-1.0, 1.0)
    df["LOG_NET_PRICE"] = np.log1p(df["BOOKINGS_NET_PRICE_USD_AMT"].clip(lower=0))

    grp = df.groupby("SUBSCRIPTION_REFERENCE_ID", sort=False)
    df["SUB_FIRST_IDX"] = grp["QUARTER_IDX"].transform("min")
    df["SUB_LAST_IDX"] = grp["QUARTER_IDX"].transform("max")
    df["SUB_TENURE_QUARTERS"] = df["QUARTER_IDX"] - df["SUB_FIRST_IDX"]
    df["SUB_PRIOR_QUARTERS_ACTIVE"] = grp.cumcount()

    # Months left on the contract term as at the quarter end.
    q_end = df["FISCAL_QUARTER_ID"].map(
        lambda q: pd.Timestamp(year=2000 + (q // 10) % 100, month=min(12, 3 * (q % 10)), day=28)
    )
    df["TERM_MONTHS_REMAINING"] = (
        (df["TERM_END_DATE"] - q_end).dt.days / 30.44
    ).fillna(0).clip(-120, 240)

    cust_subs = (
        df.groupby(["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"])["SUBSCRIPTION_REFERENCE_ID"]
        .nunique()
        .rename("CUST_SUBSCRIPTION_COUNT")
        .reset_index()
    )
    df = df.merge(cust_subs, on=["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"], how="left")

    # Target: next activity gap within the horizon.
    df = df.sort_values(["SUBSCRIPTION_REFERENCE_ID", "QUARTER_IDX"])
    df["NEXT_IDX"] = df.groupby("SUBSCRIPTION_REFERENCE_ID", sort=False)["QUARTER_IDX"].shift(-1)
    gap = df["NEXT_IDX"] - df["QUARTER_IDX"]
    df[RENEWAL_TARGET] = (
        df["NEXT_IDX"].notna() & (gap <= C.RENEWAL_HORIZON_QUARTERS)
    ).astype("int8")

    # Censoring: drop observations whose horizon is not fully observed.
    max_idx = int(df["QUARTER_IDX"].max())
    horizon_ok = df["QUARTER_IDX"] + C.RENEWAL_HORIZON_QUARTERS <= max_idx
    before = len(df)
    df = df[horizon_ok]
    print("  dropped {:,} right-censored observations".format(before - len(df)))

    for col in RENEWAL_NUMERICS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in RENEWAL_CATEGORICALS:
        df[col] = df[col].astype(str).fillna("UNKNOWN")

    keep = (
        ["SUBSCRIPTION_REFERENCE_ID", "CAV_END_CUSTOMER_BU_ID", "FISCAL_QUARTER_ID",
         "QUARTER_LABEL", RENEWAL_TARGET, "BOOKINGS_NET_PRICE_USD_AMT"]
        + RENEWAL_CATEGORICALS + RENEWAL_NUMERICS
    )
    out = df[keep]
    rate = float(out[RENEWAL_TARGET].mean()) if len(out) else 0.0
    print("  {:,} observations, observed renewal rate {:.2%}".format(len(out), rate))
    return out


# ==========================================================================
# 4. Customer expansion features
# ==========================================================================
EXPANSION_CATEGORICALS = [
    "REGION",
    "GEO_NAME",
    "SALES_ACCOUNT_GROUP_NAME",
    "EA_COMMITMENT_TYPE",
]

EXPANSION_NUMERICS = [
    "QUARTER_IDX",
    "FISCAL_QUARTER_NUM",
    "LOG_NET_PRICE",
    "DISCOUNT_RATE",
    "DISTINCT_PRODUCTS",
    "DISTINCT_BUSINESS_ENTITIES",
    "DISTINCT_PORTFOLIOS",
    "DISTINCT_SUITES",
    "DISTINCT_SUBSCRIPTIONS",
    "DISTINCT_DEALS",
    "AVG_CONTRACT_DURATION",
    "CUST_TENURE_QUARTERS",
    "PRIOR_TCV_LOG",
    "PRIOR_GROWTH_RATIO",
]

EXPANSION_TARGET = "TARGET_GROWTH_RATIO"
EXPANSION_SECONDARY = "TARGET_BREADTH_DELTA"

GROWTH_CLIP = 5.0  # cap so a single 400x outlier cannot dominate the loss


def build_expansion_features(customer: pd.DataFrame) -> pd.DataFrame:
    """
    One observation per customer per quarter.  Targets:
      * TARGET_GROWTH_RATIO  - next-4-quarter TCV / current-quarter TCV
      * TARGET_BREADTH_DELTA - change in distinct portfolios over the same span
    """
    print("\n[4/4] Customer expansion features")
    df = customer.copy().sort_values(["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"])

    df["DISCOUNT_RATE"] = safe_ratio(
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"] - df["BOOKINGS_NET_PRICE_USD_AMT"],
        df["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"],
    )
    df["DISCOUNT_RATE"] = pd.Series(df["DISCOUNT_RATE"]).clip(-1.0, 1.0)
    df["LOG_NET_PRICE"] = np.log1p(df["BOOKINGS_NET_PRICE_USD_AMT"].clip(lower=0))

    grp = df.groupby("CAV_END_CUSTOMER_BU_ID", sort=False)
    df["CUST_FIRST_IDX"] = grp["QUARTER_IDX"].transform("min")
    df["CUST_TENURE_QUARTERS"] = df["QUARTER_IDX"] - df["CUST_FIRST_IDX"]
    df["PRIOR_TCV"] = grp["BOOKINGS_NET_PRICE_USD_AMT"].shift(1)
    df["PRIOR_TCV_LOG"] = np.log1p(df["PRIOR_TCV"].fillna(0).clip(lower=0))
    df["PRIOR_GROWTH_RATIO"] = safe_ratio(
        df["BOOKINGS_NET_PRICE_USD_AMT"], df["PRIOR_TCV"]
    )
    df["PRIOR_GROWTH_RATIO"] = (
        pd.Series(df["PRIOR_GROWTH_RATIO"]).fillna(1.0).clip(0, GROWTH_CLIP)
    )

    # Forward window: total TCV booked by this customer over the next
    # RENEWAL_HORIZON_QUARTERS quarters.
    panel = df[["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX",
                "BOOKINGS_NET_PRICE_USD_AMT", "DISTINCT_PORTFOLIOS"]].copy()
    horizon = C.RENEWAL_HORIZON_QUARTERS

    fwd_frames = []
    for lag in range(1, horizon + 1):
        shifted = panel.copy()
        shifted["QUARTER_IDX"] = shifted["QUARTER_IDX"] - lag
        shifted = shifted.rename(
            columns={"BOOKINGS_NET_PRICE_USD_AMT": "FWD_TCV_PART",
                     "DISTINCT_PORTFOLIOS": "FWD_BREADTH_PART"}
        )
        fwd_frames.append(shifted)
    fwd = pd.concat(fwd_frames, ignore_index=True)
    fwd = (
        fwd.groupby(["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"])
        .agg(FWD_TCV=("FWD_TCV_PART", "sum"), FWD_BREADTH=("FWD_BREADTH_PART", "max"))
        .reset_index()
    )

    df = df.merge(fwd, on=["CAV_END_CUSTOMER_BU_ID", "QUARTER_IDX"], how="left")
    df["FWD_TCV"] = df["FWD_TCV"].fillna(0.0)
    df["FWD_BREADTH"] = df["FWD_BREADTH"].fillna(df["DISTINCT_PORTFOLIOS"])

    df[EXPANSION_TARGET] = pd.Series(
        safe_ratio(df["FWD_TCV"], df["BOOKINGS_NET_PRICE_USD_AMT"])
    ).clip(0, GROWTH_CLIP)
    df[EXPANSION_SECONDARY] = df["FWD_BREADTH"] - df["DISTINCT_PORTFOLIOS"]

    # Same censoring rule as the renewal model.
    max_idx = int(df["QUARTER_IDX"].max())
    before = len(df)
    df = df[
        (df["QUARTER_IDX"] + horizon <= max_idx)
        & (df["BOOKINGS_NET_PRICE_USD_AMT"] > 0)
        & df[EXPANSION_TARGET].notna()
    ]
    print("  dropped {:,} censored / non-positive observations".format(before - len(df)))

    for col in EXPANSION_NUMERICS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in EXPANSION_CATEGORICALS:
        df[col] = df[col].astype(str).fillna("UNKNOWN")

    keep = (
        ["CAV_END_CUSTOMER_BU_ID", "FISCAL_QUARTER_ID", "QUARTER_LABEL",
         EXPANSION_TARGET, EXPANSION_SECONDARY, "BOOKINGS_NET_PRICE_USD_AMT"]
        + EXPANSION_CATEGORICALS + EXPANSION_NUMERICS
    )
    out = df[keep]
    print("  {:,} observations, mean growth ratio {:.3f}".format(
        len(out), float(out[EXPANSION_TARGET].mean()) if len(out) else 0.0))
    return out


# ==========================================================================
# Baseline cache
# ==========================================================================
def build_baseline_cache(
    bookings: pd.DataFrame,
    discount: pd.DataFrame,
    subs: pd.DataFrame,
    customer: pd.DataFrame,
) -> dict:
    """
    Per-quarter actuals plus the cohort decomposition the scenario engine needs.

    Every figure here is a measured actual from EA 3.0 data, never a prediction.
    The levers act on these measured components.
    """
    print("\nBuilding baseline cache")

    # Discount baseline: EA3 only, from the client-specified MV grain.
    d_ea3 = discount[discount["EA_CATEGORY"] == C.EA3_CATEGORY]

    cache = {
        "meta": {
            "ea_category": C.EA3_CATEGORY,
            "service_flg": C.SERVICE_FLG,
            "renewal_horizon_quarters": C.RENEWAL_HORIZON_QUARTERS,
            "default_baseline_quarter_id": C.DEFAULT_BASELINE_QUARTER_ID,
            "forward_quarter_ids": list(C.FORWARD_QUARTER_IDS),
            "metrics": ["bookings_tcv", "effective_discount_pct", "customer_value"],
            "operating_cost_modelled": False,
        },
        "quarters": {},
    }

    all_quarters = sorted(bookings["FISCAL_QUARTER_ID"].unique().tolist())

    for qid in all_quarters:
        qidx = C.quarter_to_index(qid)

        b_q = bookings[bookings["FISCAL_QUARTER_ID"] == qid]
        c_q = customer[customer["FISCAL_QUARTER_ID"] == qid]
        d_q = d_ea3[d_ea3["FISCAL_QUARTER_ID"] == qid]
        s_q = subs[subs["FISCAL_QUARTER_ID"] == qid]

        tcv = float(b_q["BOOKINGS_NET_PRICE_USD_AMT"].sum())
        list_amt = float(b_q["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"].sum())
        acv = float(b_q["ANNUALIZED_NET_PRICE_USD_AMT"].sum())

        # Effective discount strictly from the MV, aggregate-then-divide.
        d_list = float(d_q["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"].sum())
        d_net = float(d_q["BOOKINGS_NET_PRICE_USD_AMT"].sum())
        d_resid = float(d_q["EA_RESIDUAL_CREDIT"].sum())
        d_total_credit = float(d_q["TOTAL_CREDIT_USD_AMT"].sum())
        eff_disc = scalar_ratio((d_list - d_net) + d_resid, d_list)

        customers = int(c_q["CAV_END_CUSTOMER_BU_ID"].nunique())
        customer_value = scalar_ratio(tcv, customers)

        # ---- Cohort decomposition: existing vs new customers -------------
        prior_customers = set(
            customer.loc[
                customer["QUARTER_IDX"] < qidx, "CAV_END_CUSTOMER_BU_ID"
            ].unique()
        )
        is_existing = c_q["CAV_END_CUSTOMER_BU_ID"].isin(prior_customers)
        existing_tcv = float(c_q.loc[is_existing, "BOOKINGS_NET_PRICE_USD_AMT"].sum())
        new_tcv = float(c_q.loc[~is_existing, "BOOKINGS_NET_PRICE_USD_AMT"].sum())
        existing_customers = int(is_existing.sum())
        new_customers = int((~is_existing).sum())

        # ---- Attach / breadth / cross-sell, measured ---------------------
        avg_portfolios = float(c_q["DISTINCT_PORTFOLIOS"].mean()) if len(c_q) else 0.0
        avg_products = float(c_q["DISTINCT_PRODUCTS"].mean()) if len(c_q) else 0.0
        avg_bes = float(c_q["DISTINCT_BUSINESS_ENTITIES"].mean()) if len(c_q) else 0.0
        cross_sell_rate = (
            float((c_q["DISTINCT_BUSINESS_ENTITIES"] > 1).mean()) if len(c_q) else 0.0
        )
        attach_rate = (
            float((c_q["DISTINCT_PORTFOLIOS"] > 1).mean()) if len(c_q) else 0.0
        )
        multi_suite_rate = (
            float((c_q["DISTINCT_SUITES"] > 1).mean()) if len(c_q) else 0.0
        )

        # Incremental TCV per additional business entity: the observed slope
        # of customer TCV against breadth. Used by the cross-sell lever so the
        # uplift is data-derived rather than assumed.
        if len(c_q) > 10 and c_q["DISTINCT_BUSINESS_ENTITIES"].nunique() > 1:
            x = c_q["DISTINCT_BUSINESS_ENTITIES"].astype("float64").to_numpy()
            y = c_q["BOOKINGS_NET_PRICE_USD_AMT"].astype("float64").to_numpy()
            slope = float(np.polyfit(x, y, 1)[0])
        else:
            slope = 0.0

        if len(c_q) > 10 and c_q["DISTINCT_PORTFOLIOS"].nunique() > 1:
            x = c_q["DISTINCT_PORTFOLIOS"].astype("float64").to_numpy()
            y = c_q["BOOKINGS_NET_PRICE_USD_AMT"].astype("float64").to_numpy()
            portfolio_slope = float(np.polyfit(x, y, 1)[0])
        else:
            portfolio_slope = 0.0

        # ---- Measured renewal rate --------------------------------------
        # Of the subscriptions active in the prior horizon window, what share
        # booked again in this quarter.
        window_lo = qidx - C.RENEWAL_HORIZON_QUARTERS
        prior_subs = set(
            subs.loc[
                (subs["QUARTER_IDX"] >= window_lo) & (subs["QUARTER_IDX"] < qidx),
                "SUBSCRIPTION_REFERENCE_ID",
            ].unique()
        )
        current_subs = set(s_q["SUBSCRIPTION_REFERENCE_ID"].unique())
        renewal_rate = (
            len(prior_subs & current_subs) / len(prior_subs) if prior_subs else 0.0
        )
        renewed_tcv = float(
            s_q.loc[
                s_q["SUBSCRIPTION_REFERENCE_ID"].isin(prior_subs),
                "BOOKINGS_NET_PRICE_USD_AMT",
            ].sum()
        )

        # ---- Quarter-over-quarter growth, measured ----------------------
        prev_qid = C.index_to_quarter(qidx - 1)
        prev_tcv = float(
            bookings.loc[
                bookings["FISCAL_QUARTER_ID"] == prev_qid,
                "BOOKINGS_NET_PRICE_USD_AMT",
            ].sum()
        )
        qoq_growth = scalar_ratio(tcv - prev_tcv, prev_tcv) if prev_tcv else 0.0

        cache["quarters"][str(int(qid))] = {
            "fiscal_quarter_id": int(qid),
            "quarter_label": C.quarter_label(qid),
            "quarter_idx": int(qidx),
            "is_forward_quarter": int(qid) in C.FORWARD_QUARTER_IDS,
            # headline metrics
            "bookings_tcv": tcv,
            "list_price": list_amt,
            "acv": acv,
            "effective_discount_pct": eff_disc,
            "customers": customers,
            "customer_value": customer_value,
            # discount components (MV, EA3 only)
            "discount_list": d_list,
            "discount_net": d_net,
            "discount_residual_credit": d_resid,
            "discount_total_credit": d_total_credit,
            # cohort decomposition
            "existing_customer_tcv": existing_tcv,
            "new_customer_tcv": new_tcv,
            "existing_customers": existing_customers,
            "new_customers": new_customers,
            "avg_tcv_per_existing_customer": scalar_ratio(existing_tcv, existing_customers),
            "avg_tcv_per_new_customer": scalar_ratio(new_tcv, new_customers),
            # rates measured from the data: these are the lever baselines
            "renewal_rate": renewal_rate,
            "renewed_tcv": renewed_tcv,
            "cross_sell_rate": cross_sell_rate,
            "attach_rate": attach_rate,
            "multi_suite_rate": multi_suite_rate,
            "avg_portfolios_per_customer": avg_portfolios,
            "avg_products_per_customer": avg_products,
            "avg_business_entities_per_customer": avg_bes,
            "qoq_growth_rate": qoq_growth,
            # data-derived slopes used by cross-sell / attach levers
            "tcv_per_additional_business_entity": slope,
            "tcv_per_additional_portfolio": portfolio_slope,
            # row counts for the scenario engine's model scoring
            "tcv_grain_rows": int(len(b_q)),
            "discount_grain_rows": int(len(d_q)),
        }

        print(
            "  {}  TCV {:>18,.0f}   EffDisc {:>7.2%}   Cust {:>6,}   CustVal {:>13,.0f}".format(
                C.quarter_label(qid), tcv, eff_disc, customers, customer_value
            )
        )

    return cache


# ==========================================================================
# Main
# ==========================================================================
def main() -> int:
    bookings = load(C.F_BOOKINGS, "bookings_agg")
    discount = load(C.F_DISCOUNT, "discount_agg")
    subs = load(C.F_SUBS, "subscription_panel")
    customer = load(C.F_CUSTOMER, "customer_panel")

    f_tcv = build_tcv_features(bookings, customer)
    f_tcv.to_parquet(C.F_FEAT_TCV, index=False)

    f_disc = build_discount_features(discount)
    f_disc.to_parquet(C.F_FEAT_DISCOUNT, index=False)

    f_ren = build_renewal_features(subs)
    f_ren.to_parquet(C.F_FEAT_RENEWAL, index=False)

    f_exp = build_expansion_features(customer)
    f_exp.to_parquet(C.F_FEAT_EXPANSION, index=False)

    cache = build_baseline_cache(bookings, discount, subs, customer)
    with open(C.F_BASELINE_CACHE, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=2)

    print("\nFeature engineering complete.")
    print("  {}".format(C.F_FEAT_TCV))
    print("  {}".format(C.F_FEAT_DISCOUNT))
    print("  {}".format(C.F_FEAT_RENEWAL))
    print("  {}".format(C.F_FEAT_EXPANSION))
    print("  {}".format(C.F_BASELINE_CACHE))
    print("\nNext: python 03_train_models.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
