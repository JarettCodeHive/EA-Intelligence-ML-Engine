#!/usr/bin/env python3
"""Run the complete generalized what-if pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.data import SnowflakeClient
from ea_generalized_whatif.orchestration import WhatIfOrchestrator
from ea_generalized_whatif.registry import RegistryStore
from ea_generalized_whatif.reporting import write_html_report


DEFAULT_QUESTION = (
    "What if the minimum contract duration is reduced from three years to one year? "
    "Analyze Growth using number of customers and customer size."
)


def json_object(value: str) -> dict[str, Any]:
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise argparse.ArgumentTypeError("value must be a JSON object")
    return parsed


def load_plan(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Plan file must contain a JSON object")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    parser.add_argument("--assumptions", type=json_object, default={})
    parser.add_argument(
        "--plan-file",
        help="Use a prebuilt plan for controlled testing; skips the planning Agent call.",
    )
    parser.add_argument("--no-explain", action="store_true")
    parser.add_argument(
        "--no-default-assumptions",
        action="store_true",
        help="Do not apply registry-approved fallback assumptions.",
    )
    parser.add_argument(
        "--html-output",
        default="outputs/what_if_result.html",
        help="Path for the self-contained HTML report.",
    )
    parser.add_argument(
        "--no-html",
        action="store_true",
        help="Do not generate an HTML report.",
    )
    args = parser.parse_args()

    settings = RuntimeSettings.from_env()
    registries = RegistryStore(settings.registry_dir)
    orchestrator = WhatIfOrchestrator(settings, registries)
    with SnowflakeClient(settings).connect() as connection:
        output = orchestrator.run(
            connection,
            args.question,
            assumptions=args.assumptions,
            plan_override=load_plan(args.plan_file),
            explain=not args.no_explain,
            use_default_assumptions=not args.no_default_assumptions,
        )
    if not args.no_html:
        report_path = write_html_report(output, args.html_output)
        print(f"HTML report written to: {report_path}", file=sys.stderr)
    print(json.dumps(output, indent=2, default=str))


if __name__ == "__main__":
    main()
