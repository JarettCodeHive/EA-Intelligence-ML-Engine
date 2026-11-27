#!/usr/bin/env python3
"""Generic CLI for any scenario registered by the runtime."""

import argparse
import json

from ea_whatif.agent_client import CortexAgentClient, extract_text
from ea_whatif.config import Settings
from ea_whatif.registry import ScenarioRegistry
from ea_whatif.snowflake_client import SnowflakeClient


def json_object(value: str) -> dict:
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise argparse.ArgumentTypeError("value must be a JSON object")
    return parsed


def main() -> None:
    available_scenarios = ScenarioRegistry()
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=available_scenarios.keys())
    parser.add_argument("--filters", type=json_object, default={})
    parser.add_argument("--assumptions", type=json_object, default={})
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--raw-agent-response", action="store_true")
    args = parser.parse_args()

    settings = Settings.from_env()
    registry = ScenarioRegistry(settings)
    scenario = registry.get(args.scenario)
    with SnowflakeClient(settings).session() as session:
        result = scenario.execute(session, args.filters, args.assumptions)
        print(json.dumps(result, indent=2, default=str))
        if args.explain:
            response = CortexAgentClient(settings).run_sql(
                session.connection, scenario.explanation_prompt(result)
            )
            print("\n--- AGENT EXPLANATION ---\n")
            print(
                json.dumps(response, indent=2, default=str)
                if args.raw_agent_response
                else extract_text(response)
            )


if __name__ == "__main__":
    main()
