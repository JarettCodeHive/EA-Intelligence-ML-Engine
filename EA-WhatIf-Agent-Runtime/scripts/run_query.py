#!/usr/bin/env python3
"""Verify SSO, role, warehouse, database and schema access."""

import json

from ea_whatif.config import Settings
from ea_whatif.snowflake_client import SnowflakeClient


def main() -> None:
    settings = Settings.from_env()
    context = SnowflakeClient(settings).connection_context()
    print(json.dumps(context, indent=2, default=str))


if __name__ == "__main__":
    main()
