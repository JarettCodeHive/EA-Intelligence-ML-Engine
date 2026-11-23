"""
config.py
=========
Central configuration for the EA 3.0 What-If Scenario Modeling solution.

Scope rules enforced everywhere in this project
-----------------------------------------------
* EA 3.0 data ONLY.  No ALC, no other programme, with ONE documented exception:
  the discount source MV is pulled for both 'Enterprise Agreement 3.0' and
  'A la Carte' because that is the grain of the client-supplied discount query.
  EA_CATEGORY is retained as a column and every baseline / model / scenario
  filters down to 'Enterprise Agreement 3.0' before use.
* SERVICE_FLG = 'N' (software).
* For the discount MV only: BUYING_PROGRAM_NAME <> 'EA3-Services'.

Decisions confirmed by the business owner
-----------------------------------------
* DIM_EA_SUBSCRIPTION is NOT used.  It exposes a single column
  (SUBSCRIPTION_REF_ID) and therefore contributes no model features.
* Operating Cost is NOT modelled.  No source table carries a cost, COGS or
  expense measure, so the metric is out of scope.  Reported metrics are
  Bookings TCV, Effective Discount % and Customer Value.
* Default baseline quarter is FY26-Q3 (FISCAL_QUARTER_ID = 20263).  Quarters
  20264 / 20271 / 20272 exist in the source but are forward / partial bookings.

Credentials
-----------
Nothing secret is stored in this file.  Set environment variables before
running the extract, e.g. in PowerShell:

    $env:SNOWFLAKE_ACCOUNT  = "CISCO-CISCO_AWS_US_EAST_1"
    $env:SNOWFLAKE_USER     = "RAMACHS@CISCO.COM"
    $env:SNOWFLAKE_PASSWORD = ""            # omit to use browser SSO
    $env:SNOWFLAKE_ROLE      = "CPS_CPSBIAPOC_ETL_ROLE"
    $env:SNOWFLAKE_WAREHOUSE = "CPS_CPSBIAPOC_ETL_WH"
"""

from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
MODEL_DIR = PROJECT_ROOT / "models"

DATA_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# Extract layer outputs
F_BOOKINGS = DATA_DIR / "bookings_agg.parquet"          # customer x quarter x product hierarchy
F_DISCOUNT = DATA_DIR / "discount_agg.parquet"          # client-supplied discount grain
F_SUBS = DATA_DIR / "subscription_panel.parquet"        # subscription x quarter
F_CUSTOMER = DATA_DIR / "customer_panel.parquet"        # customer x quarter
F_EXTRACT_META = DATA_DIR / "extract_meta.json"

# Feature layer outputs
F_FEAT_TCV = DATA_DIR / "features_tcv.parquet"
F_FEAT_DISCOUNT = DATA_DIR / "features_discount.parquet"
F_FEAT_RENEWAL = DATA_DIR / "features_renewal.parquet"
F_FEAT_EXPANSION = DATA_DIR / "features_expansion.parquet"
F_BASELINE_CACHE = DATA_DIR / "baseline_cache.json"

# Model repository - one .pkl per model, as required
M_TCV = MODEL_DIR / "model_tcv.pkl"
M_DISCOUNT = MODEL_DIR / "model_discount.pkl"
M_RENEWAL = MODEL_DIR / "model_renewal.pkl"
M_EXPANSION = MODEL_DIR / "model_expansion.pkl"
M_METRICS = MODEL_DIR / "training_metrics.json"

# --------------------------------------------------------------------------
# Snowflake
# --------------------------------------------------------------------------
SNOWFLAKE = {
    "account": os.environ.get("SNOWFLAKE_ACCOUNT", ""),
    "user": os.environ.get("SNOWFLAKE_USER", ""),
    "password": os.environ.get("SNOWFLAKE_PASSWORD", ""),
    "role": os.environ.get("SNOWFLAKE_ROLE", ""),
    "warehouse": os.environ.get("SNOWFLAKE_WAREHOUSE", "CPS_CPSBIAPOC_ETL_WH"),
    "database": os.environ.get("SNOWFLAKE_DATABASE", "CPS_DB"),
    "schema": os.environ.get("SNOWFLAKE_SCHEMA", "CPS_CPSBIAPOC_WI"),
    # Used only when SNOWFLAKE_PASSWORD is empty.
    "authenticator": os.environ.get("SNOWFLAKE_AUTHENTICATOR", "externalbrowser"),
}

# --------------------------------------------------------------------------
# CIRCUIT grounded-explanation API
# --------------------------------------------------------------------------
# The endpoint schema and authentication method must be confirmed with the
# Cisco CIRCUIT team.  Values remain strings here and are validated by the
# client so a malformed optional setting cannot break model execution.
CIRCUIT = {
    "api_url": os.environ.get("CIRCUIT_API_URL", ""),
    "api_token": os.environ.get("CIRCUIT_API_TOKEN", ""),
    "api_key": os.environ.get("CIRCUIT_API_KEY", ""),
    "auth_header": os.environ.get("CIRCUIT_AUTH_HEADER", "Authorization"),
    "auth_scheme": os.environ.get("CIRCUIT_AUTH_SCHEME", "Bearer"),
    "api_key_header": os.environ.get("CIRCUIT_API_KEY_HEADER", "X-API-Key"),
    "timeout_seconds": os.environ.get("CIRCUIT_TIMEOUT_SECONDS", "30"),
    "verify_ssl": os.environ.get("CIRCUIT_VERIFY_SSL", "true"),
    "data_source": os.environ.get("CIRCUIT_DATA_SOURCE", ""),
    "metadata_filter_json": os.environ.get("CIRCUIT_METADATA_FILTER_JSON", ""),
    "extra_headers_json": os.environ.get("CIRCUIT_EXTRA_HEADERS_JSON", ""),
}

# --------------------------------------------------------------------------
# Source objects
# --------------------------------------------------------------------------
TBL_BOOKINGS = "CPS_DB.CPS_CPSBIAPOC_WI.EA_ALC_BOOKINGS_POSTOA_FINANCE_DATA"
TBL_DISCOUNT_MV = "CPS_DB.CPS_CPSBIAPOC_WI.MV_ALC_EA3_CREDIT_CATEGORIZATION_DASHBOARD"

# --------------------------------------------------------------------------
# Scope filters
# --------------------------------------------------------------------------
EA3_CATEGORY = "Enterprise Agreement 3.0"
SERVICE_FLG = "N"
DISCOUNT_CATEGORIES = ("Enterprise Agreement 3.0", "A la Carte")
DISCOUNT_EXCLUDE_BUYING_PROGRAM = "EA3-Services"

# History window for extraction / training.
MIN_FISCAL_QUARTER_ID = 20221

# Default baseline quarter shown when the Streamlit app launches.
DEFAULT_BASELINE_QUARTER_ID = 20263

# Quarters considered forward-looking / incomplete.  Excluded from the
# baseline quarter picker by default and from model training targets.
FORWARD_QUARTER_IDS = (20264, 20271, 20272)

# --------------------------------------------------------------------------
# Time-based validation split (no random K-fold: that would leak future
# periods into the training window).
# --------------------------------------------------------------------------
TRAIN_MAX_QUARTER_ID = 20253
VALID_QUARTER_IDS = (20254, 20261)
TEST_QUARTER_IDS = (20262, 20263)

# --------------------------------------------------------------------------
# Renewal definition: a subscription counts as renewed if it books again
# within this many quarters of the observation quarter.
# --------------------------------------------------------------------------
RENEWAL_HORIZON_QUARTERS = 4

RANDOM_STATE = 42


# --------------------------------------------------------------------------
# Fiscal quarter helpers.  FISCAL_QUARTER_ID is encoded YYYYQ (e.g. 20263).
# --------------------------------------------------------------------------
def quarter_to_index(fiscal_quarter_id: int) -> int:
    """Map YYYYQ to a dense, monotonically increasing integer index."""
    fy, q = divmod(int(fiscal_quarter_id), 10)
    return fy * 4 + (q - 1)


def index_to_quarter(idx: int) -> int:
    """Inverse of quarter_to_index."""
    fy, q0 = divmod(int(idx), 4)
    return fy * 10 + (q0 + 1)


def quarter_label(fiscal_quarter_id: int) -> str:
    """20263 -> 'FY26-Q3'."""
    fy, q = divmod(int(fiscal_quarter_id), 10)
    return "FY{:02d}-Q{}".format(fy % 100, q)
