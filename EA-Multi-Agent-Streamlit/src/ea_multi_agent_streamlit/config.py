"""Hardcoded local configuration.

This phase intentionally does not use environment variables or a .env file.
Update this file when the Snowflake user or deployed Agent object names change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import ConfigurationError


APP_TITLE = "EA Multi-Agent What-If Analysis"
AGENT_REQUEST_TIMEOUT_SECONDS = 900
DEFAULT_QUESTION = (
    "What if the minimum term is reduced from three years to one year? "
    "What would be the impact on Growth and Operation Cost?"
)

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


def validate_qualified_name(value: str) -> str:
    """Validate an unquoted, three-part Snowflake object name."""

    parts = value.split(".")
    if len(parts) != 3 or any(not _IDENTIFIER.fullmatch(part) for part in parts):
        raise ConfigurationError(
            f"Expected an unquoted DB.SCHEMA.OBJECT name, received {value!r}"
        )
    return value


@dataclass(frozen=True)
class SnowflakeConfig:
    account: str
    user: str
    authenticator: str
    role: str
    warehouse: str
    database: str
    schema: str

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


@dataclass(frozen=True)
class AgentConfig:
    key: str
    display_name: str
    qualified_name: str
    description: str

    def __post_init__(self) -> None:
        validate_qualified_name(self.qualified_name)


# Local-only SSO settings. Snowflake container mode ignores these values and
# uses the Snowflake-provided session token instead.
SNOWFLAKE = SnowflakeConfig(
    account="cisco.us-east-1",
    user="JARRODRI@CISCO.COM",
    authenticator="externalbrowser",
    role="CPS_CPSBIAPOC_ETL_ROLE",
    warehouse="CPS_CPSBIAPOC_ETL_WH",
    database="CPS_DB",
    schema="CPS_CPSBIAPOC_BR",
)


# Confirm these two deployed object names with SHOW AGENTS IN SCHEMA before the
# first live run. Change only these constants if the Snowflake names differ.
AGENTS = (
    AgentConfig(
        key="growth",
        display_name="Growth Analysis Agent",
        qualified_name="CPS_DB.CPS_CPSBIAPOC_BR.GROWTH_AGENT",
        description="Commercial Growth, customer, contract-term, and TCV analysis.",
    ),
    AgentConfig(
        key="ops_cost",
        display_name="Operation Cost Agent",
        qualified_name="CPS_DB.CPS_CPSBIAPOC_BR.OPS_COST_AGENT",
        description="Cost-to-serve, case-volume, staffing, and cost-efficiency analysis.",
    ),
)
