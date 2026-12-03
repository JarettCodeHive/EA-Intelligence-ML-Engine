#!/usr/bin/env python3
"""Call both configured Agents without starting Streamlit."""

from __future__ import annotations

import argparse

from ea_multi_agent_streamlit.config import AGENTS, DEFAULT_QUESTION, SNOWFLAKE
from ea_multi_agent_streamlit.service import MultiAgentAnalysisService


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    args = parser.parse_args()

    report = MultiAgentAnalysisService(SNOWFLAKE, AGENTS).run(args.question)
    for result in report.results:
        print(f"\n{'=' * 80}\n{result.display_name} [{result.status}]\n{'=' * 80}")
        print(result.response_text or result.error or "No response")
        if result.warnings:
            print("Warnings:")
            for warning in result.warnings:
                print(f"- {warning}")


if __name__ == "__main__":
    main()
