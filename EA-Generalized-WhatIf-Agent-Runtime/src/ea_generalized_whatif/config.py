"""Environment-backed configuration and Snowflake identifier validation."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigurationError


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


def _env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.environ.get(name, default)
    if required and not value:
        raise ConfigurationError(f"Required environment variable {name} is not set")
    return value or ""


def validate_identifier(value: str, *, qualified: bool = False) -> str:
    parts = value.split(".") if qualified else [value]
    expected = 3 if qualified else 1
    if len(parts) != expected or any(not _IDENTIFIER.fullmatch(part) for part in parts):
        kind = "three-part Snowflake name" if qualified else "Snowflake identifier"
        raise ConfigurationError(f"Invalid {kind}: {value!r}")
    return value


def _directory(name: str, default: Path) -> Path:
    raw = os.environ.get(name)
    path = Path(raw).expanduser() if raw else default
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    if not path.is_dir():
        raise ConfigurationError(f"{name} directory does not exist: {path}")
    return path


@dataclass(frozen=True)
class RuntimeSettings:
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
    registry_dir: Path
    sql_dir: Path
    customer_id_column: str
    tcv_column: str
    acv_column: str
    duration_column: str
    term_start_column: str
    term_end_column: str
    category_column: str
    service_flag_column: str
    category_value: str
    service_flag_value: str

    @classmethod
    def from_env(cls, *, require_user: bool = True) -> "RuntimeSettings":
        settings = cls(
            account=_env("SNOWFLAKE_ACCOUNT", "cisco.us-east-1"),
            user=_env("SNOWFLAKE_USER", required=require_user),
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
                "EA_ACCOUNT_URL", "https://cisco.us-east-1.snowflakecomputing.com"
            ).rstrip("/"),
            registry_dir=_directory("EA_REGISTRY_DIR", REPOSITORY_ROOT / "config"),
            sql_dir=_directory("EA_SQL_DIR", REPOSITORY_ROOT / "sql"),
            customer_id_column=_env(
                "EA_CUSTOMER_ID_COLUMN", "CAV_END_CUSTOMER_BU_ID"
            ),
            tcv_column=_env("EA_TCV_COLUMN", "BOOKINGS_NET_PRICE_USD_AMT"),
            acv_column=_env("EA_ACV_COLUMN", "ANNUALIZED_NET_PRICE_USD_AMT"),
            duration_column=_env("EA_DURATION_COLUMN", "DV_CONTRACT_DURATION"),
            term_start_column=_env("EA_TERM_START_COLUMN", "TERM_START_DATE"),
            term_end_column=_env("EA_TERM_END_COLUMN", "TERM_END_DATE"),
            category_column=_env("EA_CATEGORY_COLUMN", "EA_CATEGORY"),
            service_flag_column=_env("EA_SERVICE_FLAG_COLUMN", "SERVICE_FLG"),
            category_value=_env("EA_CATEGORY_VALUE", "Enterprise Agreement 3.0"),
            service_flag_value=_env("EA_SERVICE_FLAG_VALUE", "N"),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        validate_identifier(self.source_table, qualified=True)
        validate_identifier(self.agent_name, qualified=True)
        for identifier in (
            self.customer_id_column,
            self.tcv_column,
            self.acv_column,
            self.duration_column,
            self.term_start_column,
            self.term_end_column,
            self.category_column,
            self.service_flag_column,
        ):
            validate_identifier(identifier)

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
