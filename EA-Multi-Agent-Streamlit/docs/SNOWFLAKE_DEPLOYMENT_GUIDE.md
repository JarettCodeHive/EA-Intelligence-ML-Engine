# Deploying EA Multi-Agent Streamlit in Snowflake

## 1. Target architecture

The application supports two execution modes from the same codebase:

| Mode | Authentication | Agent transport |
|---|---|---|
| Local development | Snowflake `externalbrowser` SSO | `SNOWFLAKE.CORTEX.DATA_AGENT_RUN` over the connector session |
| Snowflake deployment | Snowflake-injected container OAuth session token | Cortex Agent REST endpoint |

Runtime detection is automatic:

- If `/snowflake/session/token` and `SNOWFLAKE_HOST` exist, the app uses Snowflake container mode.
- Otherwise, it uses local browser SSO.

```mermaid
flowchart TD
    A[Application starts] --> B{Snowflake container token available?}
    B -- No --> L[Local browser SSO]
    L --> LS[DATA_AGENT_RUN through connector]
    B -- Yes --> C[Read Snowflake session token]
    C --> CR[Call Cortex Agent REST API]
    LS --> G[Growth Agent]
    LS --> O[Operation Cost Agent]
    CR --> G
    CR --> O
    G --> UI[Streamlit result tabs]
    O --> UI
    UI --> H[HTML download]
    UI --> P[PDF download]
```

Snowflake currently requires the Streamlit **container runtime** for applications that call Cortex Agents. The warehouse runtime does not support Cortex Agent API calls.

Official documentation:

- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
- [Cortex Agents Run API](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-run)
- [Calling a Cortex Agent from container-runtime Streamlit](https://docs.snowflake.com/en/developer-guide/streamlit/app-development/secrets-and-configuration)
- [Creating a Streamlit app](https://docs.snowflake.com/en/developer-guide/streamlit/app-development/creating-your-app)
- [Container runtime environments](https://docs.snowflake.com/en/developer-guide/streamlit/app-development/runtime-environments)

## 2. Files provided for deployment

```text
snowflake.yml                     Snowflake CLI deployment definition
snowflake/admin_setup.sql         Compute, package access, and Agent grants
snowflake/post_deploy.sql         Publish and viewer-access statements
snowflake/verify_access.sql       Read-only validation statements
pyproject.toml                    Container Python dependencies
app.py                            Streamlit entry point
src/ea_multi_agent_streamlit/     Application package
```

The deployment definition currently targets:

```text
Streamlit object: CPS_DB.CPS_CPSBIAPOC_BR.EA_MULTI_AGENT_STREAMLIT
Compute pool:     EA_STREAMLIT_POOL
Query warehouse: CPS_CPSBIAPOC_ETL_WH
Runtime:          SYSTEM$ST_CONTAINER_RUNTIME_PY3_11
```

Update `snowflake.yml` and the SQL templates together if any target object differs.

## 3. Confirm the deployed Agent names

Run:

```sql
SHOW AGENTS IN SCHEMA CPS_DB.CPS_CPSBIAPOC_BR;
```

The application currently expects:

```text
CPS_DB.CPS_CPSBIAPOC_BR.GROWTH_AGENT
CPS_DB.CPS_CPSBIAPOC_BR.OPS_COST_AGENT
```

If the real names differ, update:

1. `src/ea_multi_agent_streamlit/config.py`
2. `snowflake/admin_setup.sql`
3. `snowflake/verify_access.sql`

## 4. Administrative prerequisites

Have the Snowflake platform administrator review and execute:

```text
snowflake/admin_setup.sql
```

It creates or grants access to:

- `EA_STREAMLIT_POOL`
- `EA_STREAMLIT_PYPI_EAI`
- `CPS_CPSBIAPOC_ETL_WH`
- The target database and schema
- `SNOWFLAKE.CORTEX_AGENT_USER`
- Both Cortex Agent objects

The file intentionally does not guess the Agents' underlying tool grants. The administrator must add only the applicable privileges for:

- Semantic views and their approved tables/views
- Cortex Search services
- Custom functions or procedures
- Tool warehouses
- Referenced subagents

`USAGE` on an Agent alone is not enough. Missing tool privileges can cause the Agent to continue with warnings or fail, depending on its `tool_not_accessible` configuration.

## 5. Package repository access

The application requires PyPI packages for Streamlit, Markdown rendering, Snowflake access, HTTP requests, and PDF generation.

Snowflake recommends using an approved Snowflake Artifact Repository. The provided template uses the documented PyPI external-access fallback:

```sql
CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION EA_STREAMLIT_PYPI_EAI
  ALLOWED_NETWORK_RULES = (SNOWFLAKE.EXTERNAL_ACCESS.PYPI_RULE)
  ENABLED = TRUE;
```

The integration is declared in `snowflake.yml`:

```yaml
external_access_integrations:
  - EA_STREAMLIT_PYPI_EAI
```

If Cisco provides an approved Artifact Repository instead, replace the PyPI EAI configuration with the platform-approved repository settings.

No external secret is needed to invoke the Cortex Agents. Snowflake injects the signed-in session token into the container.

## 6. Install Snowflake CLI

Use Snowflake CLI version 3.14 or later.

Configure a CLI connection according to Cisco's approved authentication method, then verify it:

```bash
snow connection test
```

The CLI connection is used only to deploy the application. Application viewers do not use this local CLI connection.

## 7. Validate locally before deployment

From the repository:

```bash
python -m pytest -q
python scripts/test_connection.py
python scripts/test_agents.py
streamlit run app.py
```

Confirm:

- Both Agents return results.
- Agent warnings are visible.
- HTML and PDF downloads work.
- The Agent object names match the target account.

## 8. Deploy with Snowflake CLI

From the repository root:

```bash
snow streamlit deploy --open
```

The CLI reads `snowflake.yml`, uploads the declared artifacts, and creates or updates the container-runtime Streamlit object.

For a later update:

```bash
snow streamlit deploy --replace --open
```

If the CLI does not publish a live version or grant the intended viewer role, execute:

```text
snowflake/post_deploy.sql
```

The relevant statements are:

```sql
ALTER STREAMLIT CPS_DB.CPS_CPSBIAPOC_BR.EA_MULTI_AGENT_STREAMLIT
  ADD LIVE VERSION FROM LAST;

GRANT USAGE ON STREAMLIT CPS_DB.CPS_CPSBIAPOC_BR.EA_MULTI_AGENT_STREAMLIT
  TO ROLE <viewer_role>;
```

## 9. Alternative: create the app in Snowsight

If Snowflake CLI is unavailable:

1. Open **Projects → Streamlit** in Snowsight.
2. Select **Create Streamlit App**.
3. Select `CPS_DB.CPS_CPSBIAPOC_BR`.
4. Select **Run on container**.
5. Select `EA_STREAMLIT_POOL`.
6. Select `CPS_CPSBIAPOC_ETL_WH` as the query warehouse.
7. Attach the approved package repository or `EA_STREAMLIT_PYPI_EAI`.
8. Upload `app.py`, `pyproject.toml`, `.streamlit/config.toml`, and the `src/ea_multi_agent_streamlit` package.
9. Run the app and publish a live version.

For a multi-file application, Snowflake CLI or a Snowflake Workspace is normally easier than uploading files individually.

## 10. Authentication inside Snowflake

In container mode, the application:

1. Reads `/snowflake/session/token` for each Agent request.
2. Reads the Snowflake host from `SNOWFLAKE_HOST`.
3. Sends the token as:

```text
Authorization: Bearer <Snowflake session token>
X-Snowflake-Authorization-Token-Type: OAUTH
```

4. Calls:

```text
POST /api/v2/databases/{database}/schemas/{schema}/agents/{agent}:run
```

The token is never written to logs, downloads, Streamlit state, or application configuration.

The request is authorized by the signed-in user's Snowflake context. If `X-Snowflake-Role` is not supplied, Snowflake uses the user's default role. Each intended viewer must therefore have the required Agent and tool privileges through the applicable role context.

## 11. Thread safety and viewer isolation

Container-runtime Streamlit can serve several viewers concurrently.

The implementation follows these rules:

- It reads the session token for each Agent call rather than caching it globally.
- It stores each viewer's report only in `st.session_state`.
- It does not globally cache Agent responses.
- It creates HTML and PDF bytes in memory.
- It never includes raw response payloads or tokens in downloads.

If direct Snowflake SQL is added later, use:

```python
session = st.connection("snowflake").session()
```

Do not use `get_active_session()` in the container runtime because it is not thread-safe for multi-viewer Streamlit applications.

## 12. Post-deployment verification

Run the read-only checks in:

```text
snowflake/verify_access.sql
```

Then open the Streamlit application using the intended viewer role and validate:

1. The sidebar says `Snowflake container runtime`.
2. No external-browser login prompt appears.
3. Both configured Agent names appear correctly.
4. Both Agent responses complete.
5. Missing tool privileges appear as warnings or explicit errors.
6. The HTML report contains both results.
7. The PDF report contains both results.
8. A second viewer cannot see the first viewer's report.

## 13. Troubleshooting

### The sidebar says Local browser SSO

Confirm:

- `/snowflake/session/token` exists.
- `SNOWFLAKE_HOST` is available.
- The app uses `SYSTEM$ST_CONTAINER_RUNTIME_PY3_11`.

### HTTP 401 or 403 from an Agent

Check:

- `SNOWFLAKE.CORTEX_AGENT_USER` or `SNOWFLAKE.CORTEX_USER` grant.
- `USAGE` on database, schema, Agent, and tool warehouses.
- Privileges on every underlying Agent tool.
- The viewer's default role and active secondary roles.

### The app cannot install dependencies

Check:

- The approved Artifact Repository or PyPI EAI exists.
- The deployment role has `USAGE` on it.
- It is included in `snowflake.yml`.
- `reportlab`, `markdown`, `requests`, and Streamlit are approved.

### HTML works but PDF fails

Confirm that `reportlab` was installed. If Cisco policy does not permit it, retain HTML download and package an approved ReportLab wheel or use an approved PDF service.

### One Agent works and the other fails

Confirm the failing Agent's exact object name and underlying tool grants. The UI intentionally preserves the successful response and reports the failing Agent separately.

## 14. Production recommendations

- Use a dedicated viewer role rather than the ETL role beyond the POC.
- Grant only read-only access required by the two Agents and their tools.
- Use secure Agents if non-owner roles should not see their specifications.
- Configure Agent observability and monitor warnings, latency, and costs.
- Decide whether inaccessible tools should produce warnings or reject the run.
- Validate the application with more than one concurrent viewer.
- Consider background Agent runs if questions approach the synchronous timeout.
