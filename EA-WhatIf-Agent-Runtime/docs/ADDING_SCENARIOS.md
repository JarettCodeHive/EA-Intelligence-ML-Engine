# Adding a What-If Scenario

The agent can understand broad questions, but it may only return numbers for registered, governed scenarios.

For each new scenario:

1. Define the business question, lenses, metrics, eligible population and supported filters.
2. Confirm metric definitions, source columns, row grain, deduplication and inclusion/exclusion rules with the data owner.
3. Choose the evidence method for every output: observed aggregate, deterministic formula, explicit assumption, statistical extrapolation or validated ML prediction.
4. Add aggregate SQL under `sql/`. Never fetch the unrestricted fact table into Python.
5. Add a handler under `src/ea_whatif/scenarios/` that returns a small serializable result contract.
6. Register it in `src/ea_whatif/registry.py`.
7. Add tests for filters, calculations, zero denominators, missing evidence and data-quality conditions.
8. Add a scenario document and UI labels before enabling it for users.

An unsupported question should return `unavailable` with the missing input or governing rule. The LLM should not infer a financial impact by itself.
