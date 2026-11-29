# Architecture

## Components

| Component | Responsibility |
|---|---|
| Cortex Agent planner | Converts natural-language questions into a structured plan containing only registry IDs and user-supplied values |
| Plan validator | Rejects unknown combinations, values, formulas, filters and assumptions |
| Registries | Store governed metrics, levers, filters, formulas, capabilities and query mappings |
| Snowflake repository | Runs parameterized aggregate `SELECT` queries and returns a bounded result |
| Formula engine | Parses and executes restricted arithmetic expressions without `eval()` |
| Result builder | Produces metrics, deltas, evidence, limitations and provenance |
| Locked result | Adds a canonical SHA-256 integrity hash before explanation |
| Cortex Agent explainer | Explains the locked result without performing arithmetic |
| Numeric drift guard | Rejects explanation numbers that do not exist in the locked result |
| Streamlit UI | Renders structured numbers first and prose second |

## Trust boundaries

Agent output is always untrusted input. Planning JSON is schema-validated and checked against all registries. The Agent cannot supply SQL, expressions, Python, arbitrary identifiers, or unregistered capability combinations.

Registry files are trusted only after envelope, required-field, uniqueness, identifier and cross-reference validation. Formula expressions receive an additional AST safety validation at startup.

Snowflake is the execution location for filtering and aggregation. Python receives a small customer-policy aggregate and one quality row, not the source fact table.

## Failure behavior

- Planning failure: no Snowflake fact query is executed.
- Registry failure: application startup fails closed.
- Query failure: no calculation or explanation is produced.
- Missing behavior evidence: affected scenario metric is `unavailable`.
- Explanation failure: locked numerical output remains valid for CLI/UI recovery, but the current CLI surfaces the error.
- Numeric drift: explanation is rejected.

## Extensibility boundary

Changing source or target duration uses existing registries and formulas. A genuinely new question is supported without Python changes only when its metrics, lever, data aggregates, query type and formula operations are already registered. New data shapes, causal relationships, or predictive models require reviewed implementation and tests.
