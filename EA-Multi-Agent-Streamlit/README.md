# EA Multi-Agent Streamlit

A standalone Streamlit application that sends one business what-if question to two deployed Snowflake Cortex Agents:

- Growth Analysis
- Operation Cost

The application displays both responses in separate tabs and combines them into downloadable HTML and PDF reports. Each result tab begins with user-editable Foundational and AI Analysis parameters. Values are prefilled when an Agent follows the documented structured response contract and remain blank otherwise.

## Execution modes

- Runs locally on Windows, Linux, or WSL using `externalbrowser` SSO.
- Runs in Snowflake container-runtime Streamlit using the injected OAuth session token.
- Automatically detects the runtime; no manual mode toggle is required.
- Reuses one Snowflake connector session for both local Agent calls.
- Calls local Agents through `SNOWFLAKE.CORTEX.DATA_AGENT_RUN`.
- Calls deployed Agents through the Cortex Agent REST API.
- Does not use a `.env` file.
- Stores the required local configuration in `src/ea_multi_agent_streamlit/config.py`.

## Application flow

```text
Business question
    -> Streamlit
    -> local browser SSO OR Snowflake container session
    -> Growth Analysis
    -> Operation Cost
    -> two UI result tabs
    -> combined HTML or PDF download
```

## Prerequisites

- Python 3.10, 3.11, or 3.12.
- Browser access for Cisco/Snowflake SSO.
- Snowflake access to the configured account, role, warehouse, and both Agent objects.
- Access to every semantic view, function, search service, or subagent used by the deployed Agents.

## Confirm the Agent names

The repository uses these hardcoded defaults:

```text
CPS_DB.CPS_CPSBIAPOC_BR.GROWTH_AGENT
CPS_DB.CPS_CPSBIAPOC_BR.OPS_COST_AGENT
```

Before the first live run, confirm the actual deployed object names in Snowflake:

```sql
SHOW AGENTS IN SCHEMA CPS_DB.CPS_CPSBIAPOC_BR;
```

If the names differ, change only `AGENTS` in:

```text
src/ea_multi_agent_streamlit/config.py
```

The Snowflake user, role, warehouse, database, and schema are also hardcoded in that file as requested.

## Windows Terminal setup

Open PowerShell in Windows Terminal:

```powershell
cd C:\path\to\EA-Multi-Agent-Streamlit
py -3.10 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

Verify browser SSO:

```powershell
python scripts\test_connection.py
```

Call both Agents without Streamlit:

```powershell
python scripts\test_agents.py --question "What if the minimum term is reduced from three years to one year?"
```

Start the application:

```powershell
streamlit run app.py
```

## Linux or WSL setup

```bash
cd EA-Multi-Agent-Streamlit
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

Verify browser SSO:

```bash
python scripts/test_connection.py
```

Call both Agents without Streamlit:

```bash
python scripts/test_agents.py \
  --question "What if the minimum term is reduced from three years to one year?"
```

Start the application:

```bash
streamlit run app.py
```

Open the URL printed by Streamlit, normally `http://localhost:8501`.

## Using the application

1. Enter one business what-if question.
2. Select **Run Analyses**.
3. Complete the Cisco/Snowflake browser login when prompted.
4. Review the Growth and Operation Cost responses in separate tabs.
5. Edit the parameters in either section and select **Run analysis** to recalculate that Agent's analysis.
6. Download the combined response from the top of the results or download an individual Agent response from its section as HTML or PDF.

The editable response fields and expected Agent JSON are documented in [docs/AGENT_RESPONSE_CONTRACT.md](docs/AGENT_RESPONSE_CONTRACT.md).

If one Agent fails, the other Agent's successful result remains available. The failed Agent tab and exported report show the error rather than silently omitting it.

## Tests

The automated tests do not call Snowflake:

```bash
python -m pytest -q
```

The live scripts are intentionally separate because they open SSO and call real Snowflake objects.

## Project structure

```text
EA-Multi-Agent-Streamlit/
├── app.py
├── requirements.txt
├── pyproject.toml
├── .streamlit/
│   └── config.toml
├── src/ea_multi_agent_streamlit/
│   ├── config.py
│   ├── snowflake_client.py
│   ├── agent_client.py
│   ├── service.py
│   ├── models.py
│   └── reporting.py
├── scripts/
│   ├── test_connection.py
│   └── test_agents.py
├── tests/
└── docs/
    ├── ARCHITECTURE.md
    ├── AGENT_RESPONSE_CONTRACT.md
    └── SNOWFLAKE_DEPLOYMENT_GUIDE.md
```

## Security and data behavior

- No password, SSO token, or client secret is stored in the repository.
- The hardcoded user email is not a password or authentication token.
- The request JSON is sent as a bound SQL parameter.
- Agent object names are validated before being included in SQL.
- The application itself executes only the Agent invocation and connection-test queries.
- Data operations performed by an Agent depend on that deployed Agent's tools and Snowflake permissions. Configure the Agents and their tools as read-only where required.
- Raw Agent JSON is retained only in application memory for diagnostics and is not included in downloads.

## Future Snowflake deployment

Snowflake container deployment is implemented and documented in [docs/SNOWFLAKE_DEPLOYMENT_GUIDE.md](docs/SNOWFLAKE_DEPLOYMENT_GUIDE.md).

Use Streamlit in Snowflake **container runtime** for the Agent-enabled deployment. Current Snowflake documentation states that Cortex Agents APIs are not supported from Streamlit's warehouse runtime.

Deployment resources are provided in:

```text
snowflake.yml
snowflake/admin_setup.sql
snowflake/post_deploy.sql
snowflake/verify_access.sql
```

After the administrator completes the prerequisites, deploy from the repository root:

```bash
snow streamlit deploy --open
```

Inside Snowflake, the application reads `/snowflake/session/token` and calls both Cortex Agents with the signed-in Snowflake context. It does not use the hardcoded local user or `externalbrowser` configuration.
