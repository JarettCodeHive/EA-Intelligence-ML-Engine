#!/usr/bin/env python3
"""Verify browser SSO and the configured Snowflake execution context."""

from ea_multi_agent_streamlit.config import SNOWFLAKE
from ea_multi_agent_streamlit.snowflake_client import SnowflakeConnectionFactory


def main() -> None:
    with SnowflakeConnectionFactory(SNOWFLAKE).connect() as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), "
                "CURRENT_DATABASE(), CURRENT_SCHEMA()"
            )
            row = cursor.fetchone()
        finally:
            cursor.close()
    print("Snowflake connection successful")
    print(
        {
            "user": row[0],
            "role": row[1],
            "warehouse": row[2],
            "database": row[3],
            "schema": row[4],
        }
    )


if __name__ == "__main__":
    main()
