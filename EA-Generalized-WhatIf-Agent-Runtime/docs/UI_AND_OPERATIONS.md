# UI and Operations

## UI order

1. Structured Growth metrics.
2. Baseline, scenario and delta.
3. Evidence labels.
4. Annualized comparison where applicable.
5. Agent explanation.
6. Assumptions, limitations and quality.
7. Formula and query provenance.

The UI never extracts metric values from Agent prose.

## Local run

Use `streamlit run app.py` after activating the virtual environment and exporting Snowflake settings. Local `externalbrowser` authentication opens the Cisco login flow.

## Deployment

Do not use interactive browser authentication in a deployed container. Use the Cisco/Snowflake-approved workload identity, service user, OAuth or key-pair approach and managed secrets. Use a least-privilege read-only data role plus only the privileges required to invoke the Agent.

## Logging

Recommended production logs include execution ID, registry fingerprint, capability/version, formula IDs/versions, result hash, query ID/version, applied non-sensitive filters, status and timings. Do not log connector tokens, secrets, raw customer rows or unrestricted Agent payloads.
