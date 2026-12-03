# Future Snowflake Deployment Guide

## Recommended target

Deploy the application using **Streamlit in Snowflake container runtime**, not warehouse runtime.

Snowflake currently documents that Cortex Agents APIs are not supported from a Streamlit in Snowflake warehouse-runtime application. Container runtime is therefore the appropriate target for this Agent-based application.

Official references:

- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
- [Cortex Agents Run API](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-run)
- [Getting started with Streamlit in Snowflake](https://docs.snowflake.com/en/developer-guide/streamlit/getting-started/overview)
- [CREATE STREAMLIT](https://docs.snowflake.com/en/sql-reference/sql/create-streamlit)

## Required application changes

The local application uses `externalbrowser` SSO. A deployed Snowflake application must not open a browser from its runtime.

Before deployment:

1. Replace `SnowflakeConnectionFactory` with a Snowflake-runtime session or supported workload-identity adapter.
2. Continue calling the two existing Agent objects under the signed-in viewer or approved application role.
3. Remove the local user and `externalbrowser` settings from the deployed configuration.
4. Preserve the current Agent result and reporting contracts so the UI does not need to change.
5. Confirm whether PDF dependencies are available in the selected runtime. If not, generate HTML in-app and move PDF conversion to an approved service or packaged dependency.

## Access requirements

The deployment role and application viewers require the privileges approved by the Snowflake platform team, including:

- Access to the Streamlit object and its compute pool.
- Usage on the query warehouse.
- The applicable Cortex Agent API database role.
- Usage on both deployed Agent objects.
- Access to every semantic view, Cortex Search service, function, procedure, or subagent used by those Agents.

An Agent can be callable while one of its underlying tools is inaccessible. Surface all warnings returned by the Agent run so missing privileges are visible.

## Suggested deployment sequence

```mermaid
flowchart LR
    A[Local SSO application validated] --> B[Create container-runtime Streamlit project]
    B --> C[Add Snowflake runtime authentication adapter]
    C --> D[Grant Agent and tool privileges]
    D --> E[Package Streamlit and report dependencies]
    E --> F[Deploy to development]
    F --> G[Validate both Agents and downloads]
    G --> H[Promote to production]
```

## Example container-runtime definition

Confirm the runtime name, compute pool, warehouse, database, schema, and deployment process with the Snowflake platform team before running this example.

```yaml
definition_version: 2
entities:
  ea_multi_agent_streamlit:
    type: streamlit
    identifier: EA_MULTI_AGENT_STREAMLIT
    query_warehouse: CPS_CPSBIAPOC_ETL_WH
    compute_pool: <approved_compute_pool>
    runtime_name: SYSTEM$ST_CONTAINER_RUNTIME_PY3_11
    main_file: app.py
    artifacts:
      - app.py
      - pyproject.toml
      - src/**
```

Snowflake CLI 3.14 or later supports the current container-runtime deployment workflow described in the official getting-started documentation.

## Deployment validation

Validate the following before production:

- Each viewer receives only the data allowed by their Snowflake role.
- Both Agent object names resolve in the target account.
- Every underlying Agent tool is accessible.
- Agent failures and warnings are visible in the UI.
- Long-running calls respect the chosen timeout/background-run approach.
- HTML and PDF exports contain the same question and Agent responses shown in the UI.
- Reports do not expose raw Agent payloads, credentials, or Snowflake tokens.
