# Registry Guide

## Registry files

- `metrics.json`: approved metric definitions and evidence types.
- `levers.json`: supported user-controllable values and ranges.
- `filters.json`: allowlisted user filters and Snowflake columns.
- `formulas.json`: versioned deterministic expressions.
- `capabilities.json`: approved combinations of lenses, metrics, levers, formulas and queries.
- `queries.json`: reviewed SQL-template mappings.
- `assumptions.json`: approved fallback profiles and sensitivity cases used when an explicit behavioral assumption is absent.
- `simulations.json`: approved probability distributions, iteration counts, seeds and links to assumption profiles.

## Change process

1. Obtain business-owner approval.
2. Add a new version rather than silently changing the meaning of an approved entry.
3. Keep stable IDs unique.
4. Run `python scripts/validate_registries.py`.
5. Run the full test suite.
6. Review output units, evidence type, null handling and parameter bounds.
7. Deploy the registry and runtime together using the reported registry fingerprint.

## Formula language

Allowed syntax is intentionally small:

- Numeric constants.
- Declared input names.
- Parentheses.
- Addition, subtraction, multiplication and division.
- Unary plus and minus.

Function calls, attributes, indexing, lists, conditionals, imports, comparisons and arbitrary Python are rejected. Never replace the evaluator with `eval()`.

## Capability rule

The Agent may select a formula only when the selected capability explicitly allows it. Every required formula must also be present. This prevents a valid formula from being applied to an unapproved business context.

## Moving registries to Snowflake

JSON is used for the proof of concept because it is reviewable and version-controlled. Registries may later move to governed Snowflake tables if the same contracts, approval state, versions, effective dates and fingerprint/audit behavior are preserved.
