#!/usr/bin/env python3
"""Run the governed term-duration Growth scenario against Snowflake."""

import argparse
import json
from typing import Any

from ea_whatif.agent_client import CortexAgentClient, extract_text
from ea_whatif.config import Settings
from ea_whatif.scenarios.term_growth import TermGrowthScenario
from ea_whatif.snowflake_client import SnowflakeClient


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fiscal-year")
    parser.add_argument("--fiscal-quarter-id")
    parser.add_argument("--fiscal-period-id")
    parser.add_argument("--region")
    parser.add_argument("--federal")
    parser.add_argument("--country-code")
    parser.add_argument("--product-portfolio")
    parser.add_argument("--product-category")
    parser.add_argument("--product")
    parser.add_argument(
        "--customer-policy",
        choices=("all_identified", "nonzero_tcv", "positive_tcv"),
        default="all_identified",
    )
    parser.add_argument("--target-days", type=int, default=365)
    parser.add_argument("--customer-count-change-pct", type=float)
    parser.add_argument("--customer-size-change-pct", type=float)
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--raw-agent-response", action="store_true")
    return parser.parse_args()


def compact(values: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in values.items() if value is not None}


def main() -> None:
    args = arguments()
    filters = compact(
        {
            "fiscal_year": args.fiscal_year,
            "fiscal_quarter_id": args.fiscal_quarter_id,
            "fiscal_period_id": args.fiscal_period_id,
            "region": args.region,
            "federal": args.federal,
            "country_code": args.country_code,
            "product_portfolio": args.product_portfolio,
            "product_category": args.product_category,
            "product": args.product,
        }
    )
    assumptions = compact(
        {
            "customer_policy": args.customer_policy,
            "target_days": args.target_days,
            "customer_count_change_pct": args.customer_count_change_pct,
            "customer_size_change_pct": args.customer_size_change_pct,
        }
    )

    settings = Settings.from_env()
    scenario = TermGrowthScenario(settings)
    agent = CortexAgentClient(settings)
    with SnowflakeClient(settings).session() as session:
        result = scenario.execute(session, filters, assumptions)
        print(json.dumps(result, indent=2, default=str))
        if args.explain:
            response = agent.run_sql(session.connection, scenario.explanation_prompt(result))
            print("\n--- AGENT EXPLANATION ---\n")
            print(
                json.dumps(response, indent=2, default=str)
                if args.raw_agent_response
                else extract_text(response)
            )


if __name__ == "__main__":
    main()
