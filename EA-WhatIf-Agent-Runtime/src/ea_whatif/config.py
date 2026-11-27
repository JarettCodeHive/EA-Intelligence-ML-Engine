"""Environment-backed configuration with identifier validation."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


def _env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value or ""


def validate_identifier(value: str, *, qualified: bool = False) -> str:
    """Validate configuration-controlled Snowflake identifiers before interpolation."""
    parts = value.split(".") if qualified else [value]
    expected = 3 if qualified else 1
    if len(parts) != expected or any(not _IDENTIFIER.fullmatch(part) for part in parts):
        kind = "three-part Snowflake name" if qualified else "Snowflake identifier"
        raise ValueError(f"Invalid {kind}: {value!r}")
    return value


@dataclass(frozen=True)
class Settings:
    account: str
    user: str
    authenticator: str
    role: str
    warehouse: str
    database: str
    schema: str
    source_table: str
    agent_name: str
    account_url: str
    customer_id_column: str
    tcv_column: str
    acv_column: str

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            account=_env("SNOWFLAKE_ACCOUNT", "cisco.us-east-1"),
            user=_env("SNOWFLAKE_USER", required=True),
            authenticator=_env("SNOWFLAKE_AUTHENTICATOR", "externalbrowser"),
            role=_env("SNOWFLAKE_ROLE", "CPS_CPSBIAPOC_ETL_ROLE"),
            warehouse=_env("SNOWFLAKE_WAREHOUSE", "CPS_CPSBIAPOC_ETL_WH"),
            database=_env("SNOWFLAKE_DATABASE", "CPS_DB"),
            schema=_env("SNOWFLAKE_SCHEMA", "CPS_CPSBIAPOC_BR"),
            source_table=_env(
                "EA_SOURCE_TABLE",
                "CPS_DB.CPS_CPSBIAPOC_WI.EA_ALC_BOOKINGS_POSTOA_FINANCE_DATA",
            ),
            agent_name=_env(
                "EA_AGENT_NAME", "CPS_DB.CPS_CPSBIAPOC_BR.EA_MODEL_TEST"
            ),
            account_url=_env(
                "EA_ACCOUNT_URL",
                "https://cisco.us-east-1.snowflakecomputing.com",
            ).rstrip("/"),
            customer_id_column=_env(
                "EA_CUSTOMER_ID_COLUMN", "CAV_END_CUSTOMER_BU_ID"
            ),
            tcv_column=_env("EA_TCV_COLUMN", "BOOKINGS_NET_PRICE_USD_AMT"),
            acv_column=_env("EA_ACV_COLUMN", "ANNUALIZED_NET_PRICE_USD_AMT"),
        )
        validate_identifier(settings.source_table, qualified=True)
        validate_identifier(settings.agent_name, qualified=True)
        validate_identifier(settings.customer_id_column)
        validate_identifier(settings.tcv_column)
        validate_identifier(settings.acv_column)
        return settings

    @property
    def connector_kwargs(self) -> dict[str, str]:
        return {
            "account": self.account,
            "user": self.user,
            "authenticator": self.authenticator,
            "role": self.role,
            "warehouse": self.warehouse,
            "database": self.database,
            "schema": self.schema,
        }

