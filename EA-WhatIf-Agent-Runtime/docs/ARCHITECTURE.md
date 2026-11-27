# Architecture

## Goal

Support governed what-if analysis over tens of millions of Snowflake rows without downloading the fact table or asking an LLM to perform financial calculations.

## Runtime flow

1. The application maps a question to a registered scenario.
2. It validates only allowlisted filters and binds their values as query parameters.
3. The scenario handler runs aggregate SQL in Snowflake.
4. Snowflake returns a small result contract containing metrics, quality checks and provenance.
5. Optional deterministic, statistical or ML logic adds scenario estimates and labels their evidence type.
6. The Cortex Agent receives only the result contract and writes the business explanation.
7. The UI renders the structured numbers first and the explanation second.

## Scale design

There is no `LIMIT` in production aggregate queries. Removing `LIMIT 1000` alone would be unsafe because it would transfer millions of rows to Python. Instead, the SQL filters and groups at customer level inside Snowflake and returns only three policy rows plus one quality row.

For repeat workloads, the data team should provide a governed, deduplicated view or dynamic table at the correct business grain. Snowflake warehouse sizing, query history and clustering/search optimization should be reviewed only after observing real query profiles.

## Responsibility boundaries

| Layer | Responsibility |
|---|---|
| Scenario registry | Maps a supported scenario key to governed implementation |
| SQL templates | Filtering, deduplication, aggregation and quality counts |
| Scenario handler | Metric contracts, deterministic arithmetic and evidence labels |
| Statistical/ML model | Numeric behavioral estimates only when validated for the scenario |
| Cortex Agent | Interpretation and plain-language explanation |
| UI | Displays values, evidence, filters, warnings and sources |

## Security

SSO is used for local access. Runtime deployments should use an approved workload identity or service account, least-privilege roles and managed secrets. Connector session tokens, customer-level rows and credentials must never be placed in prompts or logs.
