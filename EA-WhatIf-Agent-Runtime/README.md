# EA What-If Agent Runtime

Self-contained runtime for governed EA what-if analysis over large Snowflake datasets.

The application does **not** download millions of source rows or send them to an LLM. Snowflake performs filtering, customer-level aggregation, term normalization and data-quality checks. The runtime sends only a small structured result to the configured Snowflake Cortex Agent for business-language explanation.

## Current scenario

The first registered scenario is:

> What if the minimum contract duration is reduced from three years to one year?

It is restricted to the Growth lens and reports:

1. Number of customers.
2. Customer size.

The repository is designed to add scenarios without embedding scenario-specific logic in the agent client.

## Architecture

```text
User question and approved filters
              |
              v
Scenario registry and governed handler
              |
              v
Parameterized Snowflake aggregate queries
              |
              v
Small result contract + evidence classifications
              |
              v
Snowflake Cortex Agent
              |
              v
Plain-language response
```

## Setup with `uv`

```bash
cd EA-WhatIf-Agent-Runtime
uv venv --python 3.10
source .venv/bin/activate
uv pip install -e '.[dev]'
```

Set the values from `.env.example` in the shell or approved secret-management mechanism. The runtime intentionally does not load or commit `.env` files.

Example for WSL/bash:

```bash
export SNOWFLAKE_ACCOUNT='cisco.us-east-1'
export SNOWFLAKE_USER='your.name@cisco.com'
export SNOWFLAKE_AUTHENTICATOR='externalbrowser'
export SNOWFLAKE_ROLE='CPS_CPSBIAPOC_ETL_ROLE'
export SNOWFLAKE_WAREHOUSE='CPS_CPSBIAPOC_ETL_WH'
export SNOWFLAKE_DATABASE='CPS_DB'
export SNOWFLAKE_SCHEMA='CPS_CPSBIAPOC_BR'
```

## Verify Snowflake access

```bash
python scripts/run_query.py
```

## Verify the runtime agent

The preferred test uses `SNOWFLAKE.CORTEX.DATA_AGENT_RUN` through the existing authenticated Snowflake connection:

```bash
python scripts/test_agent.py --question 'What can you help me with?'
```

To test the REST endpoint and existing connector token flow:

```bash
python scripts/test_agent_rest.py --question 'What can you help me with?'
```

## Run the term-duration scenario

Baseline only:

```bash
python scripts/run_term_growth.py
```

Filtered baseline:

```bash
python scripts/run_term_growth.py \
  --fiscal-year 2026 \
  --region Americas \
  --federal N
```

Explicit assumption-based scenario:

```bash
python scripts/run_term_growth.py \
  --customer-policy positive_tcv \
  --customer-count-change-pct 5 \
  --customer-size-change-pct -2 \
  --explain
```

The percentages above are syntax examples only. They are not approved business assumptions.

The generic entry point used as more scenarios are registered is:

```bash
python scripts/run_scenario.py term_duration_growth \
  --filters '{"fiscal_year":"2026","region":"Americas"}' \
  --assumptions '{"customer_policy":"positive_tcv"}'
```

## Safety and scale

- Source values remain in Snowflake.
- Only approved filters are accepted.
- Values are bound as query parameters.
- Table and metric identifiers are configuration-controlled and validated.
- Queries return three baseline rows plus one data-quality row, regardless of source-table size.
- No LLM performs financial arithmetic.
- No missing customer response is silently invented.
- Every output is classified as observed, calculated, assumption-based, extrapolated or unavailable.

## Repository layout

```text
.github/agents/          Local Copilot/Codex agent instructions
docs/                    Architecture, governance and scenario documentation
sql/                     Governed Snowflake query templates
src/ea_whatif/           Reusable runtime package
scripts/                 Connection, agent and scenario CLIs
tests/                   Offline unit tests
```

See [docs/ADDING_SCENARIOS.md](docs/ADDING_SCENARIOS.md) before implementing another what-if scenario.

Snowflake references: [DATA_AGENT_RUN](https://docs.snowflake.com/en/sql-reference/functions/data_agent_run-snowflake-cortex) and [Cortex Agents REST API](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-rest-api). Snowflake recommends REST for most external application integrations; `DATA_AGENT_RUN` is useful when the call runs through an existing Snowflake connection or from inside Snowflake.
