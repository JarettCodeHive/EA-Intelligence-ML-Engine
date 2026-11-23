"""
tools_make_synthetic_extracts.py
================================
OPTIONAL developer harness - not part of the production pipeline.

Generates synthetic Parquet files with exactly the schema that
01_extract_data.py produces, so that 02_feature_engineering.py,
03_train_models.py, scenario_engine.py and app.py can be smoke-tested
without a Snowflake connection.

The numbers are random. Never interpret its output as business figures.

Run:
    python tools_make_synthetic_extracts.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import config as C

extract = __import__("01_extract_data")

RNG = np.random.default_rng(7)

QUARTERS = [
    20221, 20222, 20223, 20224,
    20231, 20232, 20233, 20234,
    20241, 20242, 20243, 20244,
    20251, 20252, 20253, 20254,
    20261, 20262, 20263,
]

REGIONS = ["AMERICAS", "EMEA", "APJC"]
GEOS = ["US", "EU", "ASIA", "LATAM"]
THEATERS = ["US_COMM", "US_PS", "EMEAR", "APJ"]
BES = ["NETWORKING", "SECURITY", "COLLABORATION", "OBSERVABILITY"]
SUB_BES = ["CORE", "ENTERPRISE", "SMB"]
PORTFOLIOS = ["P_SECURE", "P_CONNECT", "P_COLLAB", "P_OBSERVE", "P_DATACENTER"]
SUITES = ["S_A", "S_B", "S_C", "S_D", "S_E", "S_F"]
PIDS = ["PML_1", "PML_2", "PML_3"]
PROGRAMS = ["EA3-Software", "EA3-Core"]
COMMIT = ["COMMIT", "NON-COMMIT"]
RTM = ["DIRECT", "PARTNER", "DISTI"]
BILLING = ["ANNUAL", "PREPAID", "MONTHLY"]

N_CUSTOMERS = 400
ROWS_PER_QUARTER = 2500


def gen_bookings() -> pd.DataFrame:
    frames = []
    for qi, qid in enumerate(QUARTERS):
        n = ROWS_PER_QUARTER
        # Customer base grows over time, so tenure / new-customer logic exercises.
        pool = int(60 + (N_CUSTOMERS - 60) * (qi / max(1, len(QUARTERS) - 1)))
        cust = RNG.integers(1000, 1000 + pool, size=n)

        list_price = RNG.lognormal(mean=10.5, sigma=1.4, size=n)
        # Discount centred near the real ~79% so the lever range is realistic.
        disc = np.clip(RNG.normal(0.78, 0.09, size=n), 0.05, 0.97)
        net = list_price * (1.0 - disc)

        frames.append(
            pd.DataFrame(
                {
                    "FISCAL_YEAR": qid // 10,
                    "FISCAL_QUARTER_ID": qid,
                    "CAV_END_CUSTOMER_BU_ID": cust,
                    "REGION": RNG.choice(REGIONS, n),
                    "GEO_NAME": RNG.choice(GEOS, n),
                    "OPERATING_THEATER_NAME": RNG.choice(THEATERS, n),
                    "BUSINESS_ENTITY_DESCR": RNG.choice(BES, n),
                    "SUB_BUSINESS_ENTITY_DESCR": RNG.choice(SUB_BES, n),
                    "PORTFOLIO_NAME": RNG.choice(PORTFOLIOS, n),
                    "SUITE_NAME": RNG.choice(SUITES, n),
                    "PID_MAPPING_LOGIC_CODE": RNG.choice(PIDS, n),
                    "BUYING_PROGRAM_NAME": RNG.choice(PROGRAMS, n),
                    "EA_COMMITMENT_TYPE": RNG.choice(COMMIT, n),
                    "DV_ROUTE_TO_MARKET_CD": RNG.choice(RTM, n),
                    "BILLING_MODEL_NAME": RNG.choice(BILLING, n),
                    "BOOKINGS_NET_PRICE_USD_AMT": net,
                    "ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT": list_price,
                    "EXTENDED_NET_PRICE_USD_AMT": net,
                    "ANNUALIZED_NET_PRICE_USD_AMT": net / 3.0,
                    "MULTIYEAR_NET_PRICE_USD_AMT": net,
                    "TOTAL_CREDIT_USD_AMT": list_price * RNG.uniform(0, 0.1, n),
                    "ORDER_QUANTITY": RNG.integers(1, 200, n),
                    "AVG_CONTRACT_DURATION": RNG.choice([12, 36, 60], n),
                    "DISTINCT_PRODUCTS": RNG.integers(1, 8, n),
                    "DISTINCT_DEALS": 1,
                    "DISTINCT_SUBSCRIPTIONS": 1,
                    "LINE_COUNT": RNG.integers(1, 20, n),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def gen_discount() -> pd.DataFrame:
    frames = []
    for qid in QUARTERS:
        n = 600
        list_price = RNG.lognormal(mean=12.0, sigma=1.2, size=n)
        disc = np.clip(RNG.normal(0.79, 0.07, size=n), 0.1, 0.96)
        net = list_price * (1.0 - disc)
        resid = list_price * RNG.uniform(0.0, 0.02, n)
        frames.append(
            pd.DataFrame(
                {
                    "FISCAL_YEAR": qid // 10,
                    "FISCAL_QUARTER_ID": qid,
                    "EA_CATEGORY": RNG.choice(
                        [C.EA3_CATEGORY, "A la Carte"], n, p=[0.8, 0.2]
                    ),
                    "REGION": RNG.choice(REGIONS, n),
                    "BUSINESS_ENTITY_DESCR": RNG.choice(BES, n),
                    "SUB_BUSINESS_ENTITY_DESCR": RNG.choice(SUB_BES, n),
                    "PID_MAPPING_LOGIC_CODE": RNG.choice(PIDS, n),
                    "PORTFOLIO_NAME": RNG.choice(PORTFOLIOS, n),
                    "SUITE_NAME": RNG.choice(SUITES, n),
                    "ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT": list_price,
                    "BOOKINGS_NET_PRICE_USD_AMT": net,
                    "EA_RESIDUAL_CREDIT": resid,
                    "TOTAL_CREDIT_USD_AMT": list_price * RNG.uniform(0, 0.08, n),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def gen_subs() -> pd.DataFrame:
    frames = []
    # A persistent subscription pool so renewal labels are non-degenerate.
    sub_ids = np.array(["SUB{:06d}".format(i) for i in range(4000)])
    for qi, qid in enumerate(QUARTERS):
        n = 1200
        picked = RNG.choice(sub_ids, n, replace=False)
        list_price = RNG.lognormal(mean=11.0, sigma=1.3, size=n)
        disc = np.clip(RNG.normal(0.78, 0.08, size=n), 0.05, 0.96)
        net = list_price * (1.0 - disc)
        start = pd.Timestamp("2021-08-01") + pd.to_timedelta(qi * 91, unit="D")
        frames.append(
            pd.DataFrame(
                {
                    "SUBSCRIPTION_REFERENCE_ID": picked,
                    "FISCAL_QUARTER_ID": qid,
                    "CAV_END_CUSTOMER_BU_ID": RNG.integers(1000, 1400, n),
                    "REGION": RNG.choice(REGIONS, n),
                    "BUSINESS_ENTITY_DESCR": RNG.choice(BES, n),
                    "PORTFOLIO_NAME": RNG.choice(PORTFOLIOS, n),
                    "EA_COMMITMENT_TYPE": RNG.choice(COMMIT, n),
                    "DV_ROUTE_TO_MARKET_CD": RNG.choice(RTM, n),
                    "AVG_CONTRACT_DURATION": RNG.choice([12, 36, 60], n),
                    "BOOKINGS_NET_PRICE_USD_AMT": net,
                    "ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT": list_price,
                    "ANNUALIZED_NET_PRICE_USD_AMT": net / 3.0,
                    "DISTINCT_PRODUCTS": RNG.integers(1, 10, n),
                    "DISTINCT_BUSINESS_ENTITIES": RNG.integers(1, 4, n),
                    "TERM_START_DATE": start,
                    "TERM_END_DATE": start + pd.Timedelta(days=1095),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def gen_customer(bookings: pd.DataFrame) -> pd.DataFrame:
    """Derive the customer panel from the synthetic bookings, as Snowflake would."""
    g = bookings.groupby(["CAV_END_CUSTOMER_BU_ID", "FISCAL_QUARTER_ID"])
    df = g.agg(
        BOOKINGS_NET_PRICE_USD_AMT=("BOOKINGS_NET_PRICE_USD_AMT", "sum"),
        ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT=("ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT", "sum"),
        ANNUALIZED_NET_PRICE_USD_AMT=("ANNUALIZED_NET_PRICE_USD_AMT", "sum"),
        TOTAL_CREDIT_USD_AMT=("TOTAL_CREDIT_USD_AMT", "sum"),
        ORDER_QUANTITY=("ORDER_QUANTITY", "sum"),
        AVG_CONTRACT_DURATION=("AVG_CONTRACT_DURATION", "mean"),
        DISTINCT_PRODUCTS=("DISTINCT_PRODUCTS", "sum"),
        DISTINCT_BUSINESS_ENTITIES=("BUSINESS_ENTITY_DESCR", "nunique"),
        DISTINCT_PORTFOLIOS=("PORTFOLIO_NAME", "nunique"),
        DISTINCT_SUITES=("SUITE_NAME", "nunique"),
        REGION=("REGION", "max"),
        GEO_NAME=("GEO_NAME", "max"),
        EA_COMMITMENT_TYPE=("EA_COMMITMENT_TYPE", "max"),
    ).reset_index()
    df["CAV_END_CUSTOMER_BU_NAME"] = "CUST_" + df["CAV_END_CUSTOMER_BU_ID"].astype(str)
    df["SALES_ACCOUNT_GROUP_NAME"] = RNG.choice(
        ["GRP_A", "GRP_B", "GRP_C"], len(df)
    )
    df["DISTINCT_SUBSCRIPTIONS"] = RNG.integers(1, 6, len(df))
    df["DISTINCT_DEALS"] = RNG.integers(1, 4, len(df))
    df["FISCAL_YEAR"] = df["FISCAL_QUARTER_ID"] // 10
    return df


def main() -> int:
    print("Generating SYNTHETIC extracts - these are not business figures.\n")

    bookings = gen_bookings()
    discount = gen_discount()
    subs = gen_subs()
    customer = gen_customer(bookings)

    for name, df, path in (
        ("bookings_agg", bookings, C.F_BOOKINGS),
        ("discount_agg", discount, C.F_DISCOUNT),
        ("subscription_panel", subs, C.F_SUBS),
        ("customer_panel", customer, C.F_CUSTOMER),
    ):
        out = extract.prepare(name, df)
        out.to_parquet(path, index=False)
        print("  wrote {} ({:,} rows)".format(path.name, len(out)))

    print("\nNow run:")
    print("  python 02_feature_engineering.py")
    print("  python 03_train_models.py")
    print("  python scenario_engine.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
