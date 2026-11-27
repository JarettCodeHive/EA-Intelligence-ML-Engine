#!/usr/bin/env python3
"""Independently test the provided connector-token REST integration."""

import argparse
import json

from ea_whatif.agent_client import CortexAgentClient, extract_text
from ea_whatif.config import Settings
from ea_whatif.snowflake_client import SnowflakeClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", default="What can you help me with?")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    settings = Settings.from_env()
    with SnowflakeClient(settings).connect() as connection:
        response = CortexAgentClient(settings).run_rest(connection, args.question)
    print(json.dumps(response, indent=2, default=str) if args.raw else extract_text(response))


if __name__ == "__main__":
    main()
