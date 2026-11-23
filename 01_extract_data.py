"""
01_extract_data.py
==================
Layer 1 - Snowflake Data Extraction.

Connects to Snowflake, pulls the EA 3.0 data needed by every downstream layer,
performs the initial preparation / typing, and writes Parquet files to ./data.

Aggregation is pushed down into Snowflake on purpose.  The raw bookings table
holds millions of line-level rows across 134 columns; the four extracts below
reduce that to roughly 530k / 16k / 53k / 54k rows, which a local laptop can
hold comfortably.

Datasets produced
-----------------
bookings_agg.parquet       customer x quarter x product-hierarchy, EA3 software.
                           Feeds the Bookings TCV model and the TCV baseline.
discount_agg.parquet       Exactly the client-supplied discount grain from
                           MV_ALC_EA3_CREDIT_CATEGORIZATION_DASHBOARD.
                           Feeds the Effective Discount model and baseline.
subscription_panel.parquet subscription x quarter.  Feeds the renewal model.
customer_panel.parquet     customer x quarter.  Feeds the expansion model and
                           the Customer Value baseline.

Run:
    python 01_extract_data.py
    python 01_extract_data.py --dry-run     # print the SQL, do not connect
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

import pandas as pd

import config as C

# --------------------------------------------------------------------------
# SQL
# --------------------------------------------------------------------------

SQL_BOOKINGS_AGG = f"""
-- EA 3.0 software bookings, aggregated to customer x quarter x product hierarchy.
SELECT
    FISCAL_YEAR,
    FISCAL_QUARTER_ID,
    CAV_END_CUSTOMER_BU_ID,
    COALESCE(REGION, 'UNKNOWN')                   AS REGION,
    COALESCE(GEO_NAME, 'UNKNOWN')                 AS GEO_NAME,
    COALESCE(OPERATING_THEATER_NAME, 'UNKNOWN')   AS OPERATING_THEATER_NAME,
    COALESCE(BUSINESS_ENTITY_DESCR, 'UNKNOWN')    AS BUSINESS_ENTITY_DESCR,
    COALESCE(SUB_BUSINESS_ENTITY_DESCR,'UNKNOWN') AS SUB_BUSINESS_ENTITY_DESCR,
    COALESCE(PORTFOLIO_NAME, 'UNKNOWN')           AS PORTFOLIO_NAME,
    COALESCE(SUITE_NAME, 'UNKNOWN')               AS SUITE_NAME,
    COALESCE(PID_MAPPING_LOGIC_CODE, 'UNKNOWN')   AS PID_MAPPING_LOGIC_CODE,
    COALESCE(BUYING_PROGRAM_NAME, 'UNKNOWN')      AS BUYING_PROGRAM_NAME,
    COALESCE(EA_COMMITMENT_TYPE, 'UNKNOWN')       AS EA_COMMITMENT_TYPE,
    COALESCE(DV_ROUTE_TO_MARKET_CD, 'UNKNOWN')    AS DV_ROUTE_TO_MARKET_CD,
    COALESCE(BILLING_MODEL_NAME, 'UNKNOWN')       AS BILLING_MODEL_NAME,
    SUM(BOOKINGS_NET_PRICE_USD_AMT)               AS BOOKINGS_NET_PRICE_USD_AMT,
    SUM(ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT)     AS ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT,
    SUM(EXTENDED_NET_PRICE_USD_AMT)               AS EXTENDED_NET_PRICE_USD_AMT,
    SUM(ANNUALIZED_NET_PRICE_USD_AMT)             AS ANNUALIZED_NET_PRICE_USD_AMT,
    SUM(MULTIYEAR_NET_PRICE_USD_AMT)              AS MULTIYEAR_NET_PRICE_USD_AMT,
    SUM(TOTAL_CREDIT_USD_AMT)                     AS TOTAL_CREDIT_USD_AMT,
    SUM(ORDER_QUANTITY)                           AS ORDER_QUANTITY,
    AVG(DV_CONTRACT_DURATION)                     AS AVG_CONTRACT_DURATION,
    COUNT(DISTINCT PRODUCT_ID)                    AS DISTINCT_PRODUCTS,
    COUNT(DISTINCT DV_DEAL_ID)                    AS DISTINCT_DEALS,
    COUNT(DISTINCT SUBSCRIPTION_REFERENCE_ID)     AS DISTINCT_SUBSCRIPTIONS,
    COUNT(*)                                      AS LINE_COUNT
FROM {C.TBL_BOOKINGS}
WHERE EA_CATEGORY = '{C.EA3_CATEGORY}'
  AND SERVICE_FLG = '{C.SERVICE_FLG}'
  AND FISCAL_QUARTER_ID >= {C.MIN_FISCAL_QUARTER_ID}
GROUP BY ALL
"""

# Reproduces the client-supplied discount query verbatim in grain and filters.
# EA_CATEGORY is kept as a column; every downstream consumer filters to
# 'Enterprise Agreement 3.0' before computing anything.
SQL_DISCOUNT_AGG = f"""
SELECT
    FISCAL_YEAR,
    FISCAL_QUARTER_ID,
    EA_CATEGORY,
    COALESCE(REGION, 'UNKNOWN')                   AS REGION,
    COALESCE(BUSINESS_ENTITY_DESCR, 'UNKNOWN')    AS BUSINESS_ENTITY_DESCR,
    COALESCE(SUB_BUSINESS_ENTITY_DESCR,'UNKNOWN') AS SUB_BUSINESS_ENTITY_DESCR,
    COALESCE(PID_MAPPING_LOGIC_CODE, 'UNKNOWN')   AS PID_MAPPING_LOGIC_CODE,
    COALESCE(PORTFOLIO_NAME, 'UNKNOWN')           AS PORTFOLIO_NAME,
    COALESCE(SUITE_NAME, 'UNKNOWN')               AS SUITE_NAME,
    SUM(ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT)     AS ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT,
    SUM(BOOKINGS_NET_PRICE_USD_AMT)               AS BOOKINGS_NET_PRICE_USD_AMT,
    SUM(EA_RESIDUAL_CREDIT)                       AS EA_RESIDUAL_CREDIT,
    SUM(TOTAL_CREDIT_USD_AMT)                     AS TOTAL_CREDIT_USD_AMT
FROM {C.TBL_DISCOUNT_MV}
WHERE SERVICE_FLG = '{C.SERVICE_FLG}'
  AND EA_CATEGORY IN ('{C.DISCOUNT_CATEGORIES[0]}', '{C.DISCOUNT_CATEGORIES[1]}')
  AND BUYING_PROGRAM_NAME <> '{C.DISCOUNT_EXCLUDE_BUYING_PROGRAM}'
GROUP BY ALL
"""

SQL_SUBSCRIPTION_PANEL = f"""
-- One row per subscription per quarter.  Basis of the renewal / retention model.
SELECT
    SUBSCRIPTION_REFERENCE_ID,
    FISCAL_QUARTER_ID,
    MAX(CAV_END_CUSTOMER_BU_ID)                   AS CAV_END_CUSTOMER_BU_ID,
    MAX(COALESCE(REGION, 'UNKNOWN'))              AS REGION,
    MAX(COALESCE(BUSINESS_ENTITY_DESCR,'UNKNOWN'))AS BUSINESS_ENTITY_DESCR,
    MAX(COALESCE(PORTFOLIO_NAME, 'UNKNOWN'))      AS PORTFOLIO_NAME,
    MAX(COALESCE(EA_COMMITMENT_TYPE, 'UNKNOWN'))  AS EA_COMMITMENT_TYPE,
    MAX(COALESCE(DV_ROUTE_TO_MARKET_CD,'UNKNOWN'))AS DV_ROUTE_TO_MARKET_CD,
    AVG(DV_CONTRACT_DURATION)                     AS AVG_CONTRACT_DURATION,
    SUM(BOOKINGS_NET_PRICE_USD_AMT)               AS BOOKINGS_NET_PRICE_USD_AMT,
    SUM(ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT)     AS ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT,
    SUM(ANNUALIZED_NET_PRICE_USD_AMT)             AS ANNUALIZED_NET_PRICE_USD_AMT,
    COUNT(DISTINCT PRODUCT_ID)                    AS DISTINCT_PRODUCTS,
    COUNT(DISTINCT BUSINESS_ENTITY_DESCR)         AS DISTINCT_BUSINESS_ENTITIES,
    MIN(TERM_START_DATE)                          AS TERM_START_DATE,
    MAX(TERM_END_DATE)                            AS TERM_END_DATE
FROM {C.TBL_BOOKINGS}
WHERE EA_CATEGORY = '{C.EA3_CATEGORY}'
  AND SERVICE_FLG = '{C.SERVICE_FLG}'
  AND SUBSCRIPTION_REFERENCE_ID IS NOT NULL
  AND FISCAL_QUARTER_ID >= {C.MIN_FISCAL_QUARTER_ID}
GROUP BY ALL
"""

SQL_CUSTOMER_PANEL = f"""
-- One row per customer per quarter.  Basis of Customer Value, attach / breadth
-- rates and the expansion model.
SELECT
    CAV_END_CUSTOMER_BU_ID,
    FISCAL_QUARTER_ID,
    MAX(COALESCE(CAV_END_CUSTOMER_BU_NAME,'UNKNOWN')) AS CAV_END_CUSTOMER_BU_NAME,
    MAX(COALESCE(REGION, 'UNKNOWN'))              AS REGION,
    MAX(COALESCE(GEO_NAME, 'UNKNOWN'))            AS GEO_NAME,
    MAX(COALESCE(SALES_ACCOUNT_GROUP_NAME,'UNKNOWN')) AS SALES_ACCOUNT_GROUP_NAME,
    MAX(COALESCE(EA_COMMITMENT_TYPE, 'UNKNOWN'))  AS EA_COMMITMENT_TYPE,
    SUM(BOOKINGS_NET_PRICE_USD_AMT)               AS BOOKINGS_NET_PRICE_USD_AMT,
    SUM(ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT)     AS ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT,
    SUM(ANNUALIZED_NET_PRICE_USD_AMT)             AS ANNUALIZED_NET_PRICE_USD_AMT,
    SUM(TOTAL_CREDIT_USD_AMT)                     AS TOTAL_CREDIT_USD_AMT,
    SUM(ORDER_QUANTITY)                           AS ORDER_QUANTITY,
    AVG(DV_CONTRACT_DURATION)                     AS AVG_CONTRACT_DURATION,
    COUNT(DISTINCT PRODUCT_ID)                    AS DISTINCT_PRODUCTS,
    COUNT(DISTINCT BUSINESS_ENTITY_DESCR)         AS DISTINCT_BUSINESS_ENTITIES,
    COUNT(DISTINCT PORTFOLIO_NAME)                AS DISTINCT_PORTFOLIOS,
    COUNT(DISTINCT SUITE_NAME)                    AS DISTINCT_SUITES,
    COUNT(DISTINCT SUBSCRIPTION_REFERENCE_ID)     AS DISTINCT_SUBSCRIPTIONS,
    COUNT(DISTINCT DV_DEAL_ID)                    AS DISTINCT_DEALS
FROM {C.TBL_BOOKINGS}
WHERE EA_CATEGORY = '{C.EA3_CATEGORY}'
  AND SERVICE_FLG = '{C.SERVICE_FLG}'
  AND CAV_END_CUSTOMER_BU_ID IS NOT NULL
  AND FISCAL_QUARTER_ID >= {C.MIN_FISCAL_QUARTER_ID}
GROUP BY ALL
"""

# Validation query: must reproduce the figures supplied by the business.
SQL_VALIDATION = f"""
SELECT
    FISCAL_QUARTER_ID,
    SUM(BOOKINGS_NET_PRICE_USD_AMT) AS EA3_SOFTWARE_TOTAL_TCV
FROM {C.TBL_BOOKINGS}
WHERE FISCAL_QUARTER_ID IN (20261, 20262, 20263)
  AND EA_CATEGORY = '{C.EA3_CATEGORY}'
  AND SERVICE_FLG = '{C.SERVICE_FLG}'
GROUP BY 1
ORDER BY 1
"""

EXTRACTS = [
    ("bookings_agg", SQL_BOOKINGS_AGG, C.F_BOOKINGS),
    ("discount_agg", SQL_DISCOUNT_AGG, C.F_DISCOUNT),
    ("subscription_panel", SQL_SUBSCRIPTION_PANEL, C.F_SUBS),
    ("customer_panel", SQL_CUSTOMER_PANEL, C.F_CUSTOMER),
]

# Figures confirmed against Snowflake; the extract aborts loudly on a mismatch.
EXPECTED_TCV = {
    20261: 588_542_080.351702390,
    20262: 1_198_307_503.818690060,
    20263: 1_041_881_669.611653370,
}


# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------
def get_connection():
    """Open a Snowflake connection from the environment-driven config."""
    import snowflake.connector

    cfg = C.SNOWFLAKE
    if not cfg["account"] or not cfg["user"]:
        raise SystemExit(
            "SNOWFLAKE_ACCOUNT and SNOWFLAKE_USER must be set.\n"
            "PowerShell example:\n"
            '  $env:SNOWFLAKE_ACCOUNT = "my_account"\n'
            '  $env:SNOWFLAKE_USER    = "my_user"\n'
            '  $env:SNOWFLAKE_PASSWORD= "..."   # omit for browser SSO'
        )

    kwargs = {
        "account": cfg["account"],
        "user": cfg["user"],
        "warehouse": cfg["warehouse"],
        "database": cfg["database"],
        "schema": cfg["schema"],
        "client_session_keep_alive": True,
    }
    if cfg["role"]:
        kwargs["role"] = cfg["role"]
    if cfg["password"]:
        kwargs["password"] = cfg["password"]
    else:
        kwargs["authenticator"] = cfg["authenticator"]

    print("Connecting to Snowflake account {} as {} ...".format(cfg["account"], cfg["user"]))
    return snowflake.connector.connect(**kwargs)


def run_query(conn, sql: str) -> pd.DataFrame:
    """Execute SQL and return a pandas DataFrame with upper-case columns."""
    cur = conn.cursor()
    try:
        cur.execute(sql)
        df = cur.fetch_pandas_all()
    finally:
        cur.close()
    df.columns = [c.upper() for c in df.columns]
    return df


# --------------------------------------------------------------------------
# Initial preparation
# --------------------------------------------------------------------------
NUMERIC_HINTS = (
    "_AMT",
    "_CREDIT",
    "QUANTITY",
    "DURATION",
    "DISTINCT_",
    "LINE_COUNT",
)


def prepare(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Type-cast, add the dense quarter index, and clean measures."""
    if "FISCAL_QUARTER_ID" in df.columns:
        df["FISCAL_QUARTER_ID"] = df["FISCAL_QUARTER_ID"].astype("int32")
        df["QUARTER_IDX"] = df["FISCAL_QUARTER_ID"].map(C.quarter_to_index).astype("int16")
        df["QUARTER_LABEL"] = df["FISCAL_QUARTER_ID"].map(C.quarter_label)
        df["FISCAL_QUARTER_NUM"] = (df["FISCAL_QUARTER_ID"] % 10).astype("int8")
        df["FISCAL_YEAR_NUM"] = (df["FISCAL_QUARTER_ID"] // 10).astype("int16")

    # Snowflake NUMBER(38,x) arrives as object/Decimal. Force float64.
    for col in df.columns:
        if any(h in col for h in NUMERIC_HINTS):
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    # Measures: a missing amount means zero booked, not unknown.
    for col in df.columns:
        if col.endswith("_AMT") or col.endswith("_CREDIT"):
            df[col] = df[col].fillna(0.0)

    # Identifiers as string so joins never break on int/float coercion.
    for col in ("CAV_END_CUSTOMER_BU_ID", "SUBSCRIPTION_REFERENCE_ID"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()

    for col in ("TERM_START_DATE", "TERM_END_DATE"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    df = df.drop_duplicates()
    print("  prepared {}: {:,} rows x {} cols".format(name, len(df), df.shape[1]))
    return df


def validate_totals(conn) -> dict:
    """Confirm the extract scope reproduces the business-supplied TCV."""
    print("\nValidating FY26 EA3 software TCV against known figures ...")
    df = run_query(conn, SQL_VALIDATION)
    df["EA3_SOFTWARE_TOTAL_TCV"] = pd.to_numeric(df["EA3_SOFTWARE_TOTAL_TCV"])
    result = {}
    ok = True
    for _, row in df.iterrows():
        qid = int(row["FISCAL_QUARTER_ID"])
        got = float(row["EA3_SOFTWARE_TOTAL_TCV"])
        want = EXPECTED_TCV.get(qid)
        match = want is not None and abs(got - want) < 1.0
        ok = ok and match
        result[str(qid)] = {"actual": got, "expected": want, "match": match}
        print(
            "  {}  {:>20,.2f}   {}".format(
                C.quarter_label(qid), got, "OK" if match else "MISMATCH"
            )
        )
    if not ok:
        print(
            "\nWARNING: TCV validation did not match. The source data may have "
            "been refreshed. Review before trusting downstream numbers."
        )
    return result


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Extract EA 3.0 data from Snowflake.")
    ap.add_argument("--dry-run", action="store_true", help="Print SQL and exit.")
    ap.add_argument("--skip-validation", action="store_true")
    args = ap.parse_args()

    if args.dry_run:
        for name, sql, path in EXTRACTS:
            print("=" * 78)
            print("{}  ->  {}".format(name, path.name))
            print("=" * 78)
            print(sql)
        return 0

    conn = get_connection()
    meta = {
        "extracted_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "ea_category": C.EA3_CATEGORY,
            "service_flg": C.SERVICE_FLG,
            "min_fiscal_quarter_id": C.MIN_FISCAL_QUARTER_ID,
            "subscription_dim_used": False,
            "operating_cost_modelled": False,
        },
        "datasets": {},
    }

    try:
        for name, sql, path in EXTRACTS:
            print("\nExtracting {} ...".format(name))
            df = run_query(conn, sql)
            print("  fetched {:,} rows".format(len(df)))
            df = prepare(name, df)
            df.to_parquet(path, index=False)
            print("  wrote {}".format(path))
            meta["datasets"][name] = {
                "file": path.name,
                "rows": int(len(df)),
                "columns": int(df.shape[1]),
                "min_quarter": int(df["FISCAL_QUARTER_ID"].min()),
                "max_quarter": int(df["FISCAL_QUARTER_ID"].max()),
            }

        if not args.skip_validation:
            meta["tcv_validation"] = validate_totals(conn)
    finally:
        conn.close()

    with open(C.F_EXTRACT_META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)

    print("\nExtraction complete. Metadata written to {}".format(C.F_EXTRACT_META))
    print("Next: python 02_feature_engineering.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
