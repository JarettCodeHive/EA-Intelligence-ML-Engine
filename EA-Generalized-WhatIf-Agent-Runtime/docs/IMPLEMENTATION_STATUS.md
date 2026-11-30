# Implementation Status

## Phase 1: Contracts and governance

Implemented JSON planning contract, evidence vocabulary, locked result contract, provisional definitions and client-confirmation document. Business approval remains an external production gate.

## Phase 2: External registries

Implemented metric, lever, filter, formula, capability and query registries with envelope validation, required fields, unique IDs, cross-references and fingerprinting.

Implemented an approved POC assumption-profile registry with downside, neutral, moderate and upside customer-count cases. The moderate case is applied by default when the Agent selects the matching capability and no explicit assumption is supplied.

Implemented a registry-driven Monte Carlo engine using a reproducible triangular distribution, 10,000 iterations and a fixed seed. Results include P10, P50, mean, P90, probability above baseline and a histogram in JSON, HTML and Streamlit.

## Phase 3: Agent planning

Implemented planning prompt, JSON extraction, schema validation, capability/formula allowlists, parameter bounds, filter validation and clarification/unsupported handling.

## Phase 4: Generalized Snowflake retrieval

Implemented parameterized baseline and target durations, allowlisted filters, source-side customer aggregation, target-duration evidence, quality checks and a read-only SQL guard.

## Phase 5: Safe formula execution

Implemented restricted AST arithmetic, input/finite/zero checks, registry-selected formulas and formula provenance. No `eval()` is used.

## Phase 6: Locked results and explanation

Implemented canonical SHA-256 result locking, explanation prompting, pre/post integrity checks and numeric-drift rejection.

## Phase 7: UI

Implemented Streamlit UI showing structured metrics before prose, evidence, annualized values, assumptions, limitations, quality and provenance.

## Phase 8: Tests

Implemented offline tests for registries, formulas, unsafe syntax, plan validation, one- and two-year scenarios, SQL safety, parameter binding, locked-result tampering, Agent JSON and numeric drift.

## Phase 9: Extension mechanism

Implemented the registry and capability framework. Additional questions still require approved registry entries, reviewed SQL where the data shape changes, and validated models where behavioral prediction is requested.

## Not validated in this environment

- Live Cisco SSO.
- Live source-table query performance and data correctness.
- Live Cortex Agent planning compliance.
- Live explanation compliance.
- Streamlit deployment identity and networking.

These require the target Cisco Snowflake environment and approved access.

## Snowflake type compatibility

Source TCV, ACV and duration values are converted to `VARCHAR` before
`TRY_TO_DOUBLE`. This supports numeric source columns while retaining tolerant parsing
for text-backed values and avoids Snowflake's unsupported `TRY_CAST(NUMBER AS FLOAT)`
compilation path.
