#!/usr/bin/env python3
"""Independently verify the configured Cortex Agent."""

import argparse
import json

from ea_generalized_whatif.agent_client import CortexAgentClient, extract_text
from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.data import SnowflakeClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", default="What can you help me with?")
    parser.add_argument("--transport", choices=("sql", "rest"), default="sql")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    settings = RuntimeSettings.from_env()
    agent = CortexAgentClient(settings)
    with SnowflakeClient(settings).connect() as connection:
        response = (
            agent.run_sql(connection, args.question)
            if args.transport == "sql"
            else agent.run_rest(connection, args.question)
        )
    print(json.dumps(response, indent=2) if args.raw else extract_text(response))


if __name__ == "__main__":
    main()
