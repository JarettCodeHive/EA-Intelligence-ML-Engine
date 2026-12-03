# Architecture

## Dual-runtime flow

```mermaid
flowchart TD
    U[User enters one what-if question] --> UI[Streamlit application]
    UI --> R{Execution runtime}
    R --> SSO[Local browser SSO]
    R --> TOK[Snowflake container token]
    SSO --> C[One Snowflake connection]
    TOK --> REST[Cortex Agent REST API]

    C --> G[Growth Analysis Agent]
    C --> O[Operation Cost Agent]
    REST --> G
    REST --> O

    G --> GR[Growth response]
    O --> OR[Operation Cost response]

    GR --> UI
    OR --> UI

    UI --> H[HTML download]
    UI --> P[PDF download]
```

Local mode calls both Agent objects through `SNOWFLAKE.CORTEX.DATA_AGENT_RUN` and reuses one external-browser SSO connection. Snowflake container mode reads the injected OAuth session token for each request and calls each Agent's REST endpoint. Runtime selection is automatic.

## Responsibilities

| Component | Responsibility |
|---|---|
| Streamlit UI | Collect the question, render both responses, and expose downloads |
| Snowflake connector | Authenticate locally through Cisco browser SSO |
| Local Agent client | Execute `DATA_AGENT_RUN` through the connector session |
| Container Agent client | Call the Cortex Agent REST endpoint with the Snowflake session token |
| Growth Agent | Return the configured Growth analysis |
| Operation Cost Agent | Return the configured cost-to-serve analysis |
| Reporting module | Combine both results into HTML and PDF bytes |

## Failure isolation

Each Agent call has its own result status. If one Agent fails, the application preserves and displays the other Agent's successful response. The combined download records the error instead of silently omitting it.

## Configuration boundary

Local connection settings and Agent names are stored in `src/ea_multi_agent_streamlit/config.py`. There is no `.env` file. Container mode ignores the local user/authenticator and uses the Snowflake-provided host and token. The application validates both Agent names as three-part Snowflake identifiers.

The request body and business question are passed as a bound SQL parameter. Only the validated Agent object name is inserted into the SQL statement.
