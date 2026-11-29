#!/usr/bin/env python3
"""Call and validate only the Agent planning stage; no data query is executed."""

import argparse
import json

from ea_generalized_whatif.agent_client import CortexAgentClient
from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.data import SnowflakeClient
from ea_generalized_whatif.planning import AgentPlanner, PlanValidator
from ea_generalized_whatif.registry import RegistryStore


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--assumptions", default="{}")
    args = parser.parse_args()
    assumptions = json.loads(args.assumptions)
    if not isinstance(assumptions, dict):
        raise ValueError("--assumptions must be a JSON object")

    settings = RuntimeSettings.from_env()
    registries = RegistryStore(settings.registry_dir)
    planner = AgentPlanner(CortexAgentClient(settings), registries)
    with SnowflakeClient(settings).connect() as connection:
        proposed, _ = planner.plan(connection, args.question, assumptions)
    validated = PlanValidator(registries).validate(proposed, assumptions)
    print(json.dumps(validated, indent=2))


if __name__ == "__main__":
    main()
