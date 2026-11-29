#!/usr/bin/env python3
"""Verify Snowflake SSO and execution context."""

import json

from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.data import SnowflakeClient


def main() -> None:
    settings = RuntimeSettings.from_env()
    print(
        json.dumps(
            SnowflakeClient(settings).connection_context(), indent=2, default=str
        )
    )


if __name__ == "__main__":
    main()
