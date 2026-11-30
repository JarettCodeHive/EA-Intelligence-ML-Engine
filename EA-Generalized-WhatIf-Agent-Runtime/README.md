# EA Generalized What-If Agent Runtime

Registry-driven, read-only EA what-if analysis over Snowflake data using the existing Snowflake Cortex Agent for question planning and final explanation.

The Agent does not invent formulas or perform financial arithmetic. It selects approved IDs from version-controlled registries. Snowflake returns governed aggregates, a restricted formula engine calculates the scenario, and a hash-locked result is passed back to the Agent for explanation.

## Implemented scope

- Lens: Growth.
- Lever: minimum contract duration.
- Metrics: number of customers and customer size.
- Source and target durations are parameters rather than one-year constants.
- Both 36-to-12-month and 36-to-24-month plans use the same code path.
- Customer behavior remains unavailable unless an explicit approved assumption or future validated model supplies it.

## Runtime flow

```text
Question
  -> Cortex Agent planning JSON
  -> registry validation
  -> aggregate SELECT queries in Snowflake
  -> safe registry formula execution
  -> hash-locked result
  -> Cortex Agent explanation
  -> CLI or Streamlit UI
```

## Requirements

- Python 3.10, 3.11, or 3.12.
- Access to the configured Snowflake account, warehouse, source table, and Cortex Agent.
- A browser session for local `externalbrowser` authentication.
- An approved workload identity for deployed environments.

## Linux or WSL setup

```bash
cd EA-Generalized-WhatIf-Agent-Runtime
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

Configure the current shell:

```bash
export SNOWFLAKE_ACCOUNT='cisco.us-east-1'
export SNOWFLAKE_USER='your.name@cisco.com'
export SNOWFLAKE_AUTHENTICATOR='externalbrowser'
export SNOWFLAKE_ROLE='CPS_CPSBIAPOC_ETL_ROLE'
export SNOWFLAKE_WAREHOUSE='CPS_CPSBIAPOC_ETL_WH'
export SNOWFLAKE_DATABASE='CPS_DB'
export SNOWFLAKE_SCHEMA='CPS_CPSBIAPOC_BR'
export EA_SOURCE_TABLE='CPS_DB.CPS_CPSBIAPOC_WI.EA_ALC_BOOKINGS_POSTOA_FINANCE_DATA'
export EA_AGENT_NAME='CPS_DB.CPS_CPSBIAPOC_BR.EA_MODEL_TEST'
```

## Windows Terminal setup

Open Windows Terminal using PowerShell:

```powershell
cd C:\path\to\EA-Generalized-WhatIf-Agent-Runtime
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

If script activation is blocked, allow it for only the current terminal session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Configure the current PowerShell session:

```powershell
$env:SNOWFLAKE_ACCOUNT = 'cisco.us-east-1'
$env:SNOWFLAKE_USER = 'your.name@cisco.com'
$env:SNOWFLAKE_AUTHENTICATOR = 'externalbrowser'
$env:SNOWFLAKE_ROLE = 'CPS_CPSBIAPOC_ETL_ROLE'
$env:SNOWFLAKE_WAREHOUSE = 'CPS_CPSBIAPOC_ETL_WH'
$env:SNOWFLAKE_DATABASE = 'CPS_DB'
$env:SNOWFLAKE_SCHEMA = 'CPS_CPSBIAPOC_BR'
$env:EA_SOURCE_TABLE = 'CPS_DB.CPS_CPSBIAPOC_WI.EA_ALC_BOOKINGS_POSTOA_FINANCE_DATA'
$env:EA_AGENT_NAME = 'CPS_DB.CPS_CPSBIAPOC_BR.EA_MODEL_TEST'
```

Environment variables are session-scoped and are intentionally not loaded from a committed `.env` file.

## Offline validation

Linux/WSL:

```bash
python scripts/validate_registries.py
python -m pytest -q
```

Windows PowerShell:

```powershell
python scripts\validate_registries.py
python -m pytest -q
```

## Verify live services

```bash
python scripts/run_query.py
python scripts/test_agent.py --question "What can you help me with?"
```

Test only the Agent planning stage; this does not query the source table:

```bash
python scripts/test_planner.py \
  "What if minimum contract duration changes from three years to two years? Analyze Growth using number of customers and customer size."
```

## Run the complete CLI pipeline

The default question is the 36-to-12-month Growth scenario:

```bash
python scripts/run_what_if.py
```

When no customer-count percentage is supplied, the Agent-selected capability activates
the registry-approved POC profile in `config/assumptions.json`. The moderate case
(`+5%`) is used for the primary assumption-based result, and the report also shows the
complete downside (`-5%`), neutral (`0%`), moderate (`+5%`), and upside (`+10%`)
sensitivity range. These values are assumptions, not historical or ML predictions.

The same approved range also drives a reproducible 10,000-iteration triangular Monte
Carlo simulation. JSON, HTML, and Streamlit show P10, P50, mean, P90, probability above
baseline, and a histogram. See [docs/MONTE_CARLO_APPROACH.md](docs/MONTE_CARLO_APPROACH.md).

To disable this fallback and keep scenario customer count unavailable:

```bash
python scripts/run_what_if.py --no-default-assumptions
```

Every successful run prints the complete JSON result and also creates a self-contained
HTML report at `outputs/what_if_result.html`. To choose another location:

```bash
python scripts/run_what_if.py --html-output outputs/my_scenario.html
```

To produce JSON only:

```bash
python scripts/run_what_if.py --no-html
```

Open the default report on Windows:

```powershell
start outputs\what_if_result.html
```

Open it on Linux/WSL:

```bash
xdg-open outputs/what_if_result.html
```

Use another duration without changing code:

```bash
python scripts/run_what_if.py --question \
  "What if minimum contract duration changes from three years to two years? Analyze Growth using number of customers and customer size."
```

Explicit testing assumptions must be supplied separately and are labelled `assumption_based`:

```bash
python scripts/run_what_if.py \
  --question "Assume customer count increases by five percent when minimum duration changes from three years to one year. Analyze Growth using number of customers and customer size." \
  --assumptions '{"customer_count_change_pct":5}'
```

For controlled integration testing, bypass only the planning Agent by using a validated plan fixture:

```bash
python scripts/run_what_if.py \
  --plan-file tests/fixtures/plan_36_to_24.json \
  --question "Controlled 36-to-24-month Growth test" \
  --no-explain
```

This still executes the aggregate Snowflake queries.

## Run the Streamlit UI

Linux/WSL:

```bash
streamlit run app.py
```

Windows PowerShell:

```powershell
streamlit run app.py
```

The UI renders structured numbers before Agent prose and shows evidence labels, assumptions, limitations, quality checks, formula provenance, and result integrity.

## Read-only behavior

- Registered SQL must begin with `SELECT` or `WITH`.
- A runtime guard rejects write, DDL, procedure, and multi-statement SQL.
- Filter values are bound parameters.
- Raw customer records are not returned to Python or sent to the Agent.
- The Cortex Agent is called through `SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN(...)`.

Use a dedicated least-privilege read-only role in production even though the application code is read-only.

## Repository layout

```text
.github/agents/                 Local development Agent instructions
config/                         Versioned business registries
docs/                           Architecture, contracts, governance, operations
scripts/                        Validation, connection, Agent, and runtime CLIs
sql/                            Reviewed aggregate SELECT templates
src/ea_generalized_whatif/      Runtime package
tests/                          Offline controls and plan fixtures
app.py                          Streamlit UI
requirements.txt                Linux and Windows dependencies
```

## Production gates

The implementation treats current business definitions as provisional. Before production, the client/data owner must approve customer grain, TCV, ACV, duration, row deduplication, population rules, customer policies, filter catalogue, formula ownership, and the Cortex Agent configuration. See [docs/CLIENT_CONFIRMATIONS.md](docs/CLIENT_CONFIRMATIONS.md).

For a non-technical presentation of the approach, see [docs/GENERAL_APPROACH.md](docs/GENERAL_APPROACH.md).
