import json
from pathlib import Path

import pytest

from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.registry import RegistryStore


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings():
    return RuntimeSettings(
        account="example",
        user="tester",
        authenticator="externalbrowser",
        role="READ_ONLY_ROLE",
        warehouse="WH",
        database="DB",
        schema="SCHEMA",
        source_table="DB.SCHEMA.SOURCE",
        agent_name="DB.SCHEMA.AGENT",
        account_url="https://example.snowflakecomputing.com",
        registry_dir=ROOT / "config",
        sql_dir=ROOT / "sql",
        customer_id_column="CUSTOMER_ID",
        tcv_column="TCV_USD",
        acv_column="ACV_USD",
        duration_column="DURATION_MONTHS",
        term_start_column="TERM_START_DATE",
        term_end_column="TERM_END_DATE",
        category_column="EA_CATEGORY",
        service_flag_column="SERVICE_FLG",
        category_value="Enterprise Agreement 3.0",
        service_flag_value="N",
    )


@pytest.fixture
def registries(settings):
    return RegistryStore(settings.registry_dir)


@pytest.fixture
def plan_12():
    return json.loads((ROOT / "tests/fixtures/plan_36_to_12.json").read_text())


@pytest.fixture
def plan_24():
    return json.loads((ROOT / "tests/fixtures/plan_36_to_24.json").read_text())


@pytest.fixture
def aggregate_data():
    return {
        "baseline_rows": [
            {
                "customer_policy": "all_identified",
                "customer_count": 100,
                "total_tcv_usd": 300000,
                "average_tcv_per_customer_usd": 3000,
                "total_acv_usd": 100000,
                "average_acv_per_customer_usd": 1000,
                "eligible_source_rows": 250,
                "valid_term_date_row_coverage_pct": 95,
            },
            {
                "customer_policy": "positive_tcv",
                "customer_count": 80,
                "total_tcv_usd": 280000,
                "average_tcv_per_customer_usd": 3500,
                "total_acv_usd": 95000,
                "average_acv_per_customer_usd": 1187.5,
                "eligible_source_rows": 210,
                "valid_term_date_row_coverage_pct": 96,
            },
        ],
        "quality": {
            "rows_after_population_filters": 1000,
            "identified_customers": 400,
            "baseline_duration_rows": 250,
            "target_duration_rows": 0,
            "duration_date_mismatch_rows": 4,
            "missing_duration_rows": 10,
        },
        "query_provenance": {
            "query_id": "growth_contract_duration_baseline_v1",
            "query_version": 1,
            "source_table": "DB.SCHEMA.SOURCE",
            "raw_rows_returned": False,
            "read_only": True,
        },
    }
