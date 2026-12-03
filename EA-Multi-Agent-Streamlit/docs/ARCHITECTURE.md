# Architecture

## Local phase

```mermaid
flowchart TD
    U[User enters one what-if question] --> UI[Streamlit application]
    UI --> SSO[Snowflake browser SSO]
    SSO --> C[One Snowflake connection]

    C --> G[Growth Analysis Agent]
    C --> O[Operation Cost Agent]

    G --> GR[Growth response]
    O --> OR[Operation Cost response]

    GR --> UI
    OR --> UI

    UI --> H[HTML download]
    UI --> P[PDF download]
```

The local application calls both deployed Cortex Agent objects through `SNOWFLAKE.CORTEX.DATA_AGENT_RUN`. One external-browser SSO connection is opened for an analysis run and reused sequentially for both calls.

## Responsibilities

| Component | Responsibility |
|---|---|
| Streamlit UI | Collect the question, render both responses, and expose downloads |
| Snowflake connector | Authenticate locally through Cisco browser SSO |
| Agent client | Build the Agent request and execute `DATA_AGENT_RUN` |
| Growth Agent | Return the configured Growth analysis |
| Operation Cost Agent | Return the configured cost-to-serve analysis |
| Reporting module | Combine both results into HTML and PDF bytes |

## Failure isolation

Each Agent call has its own result status. If one Agent fails, the application preserves and displays the other Agent's successful response. The combined download records the error instead of silently omitting it.

## Configuration boundary

Phase one intentionally stores connection and Agent object names in `src/ea_multi_agent_streamlit/config.py`. There is no `.env` file. The application validates both Agent names as three-part Snowflake identifiers before using them in SQL.

The request body and business question are passed as a bound SQL parameter. Only the validated Agent object name is inserted into the SQL statement.
