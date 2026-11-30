# Cortex Agent Contracts

## Planning call

The planning Agent receives the user question, explicit application assumptions and a compact capability catalogue. It must return JSON only.

A supported response contains:

```json
{
  "status": "supported",
  "scenario_capability_id": "growth_contract_duration",
  "lens": "growth",
  "metrics": ["number_of_customers", "customer_size"],
  "levers": {
    "minimum_contract_duration": {
      "baseline_months": 36,
      "target_months": 24
    }
  },
  "filters": {},
  "formula_ids": ["duration_value_normalization_v1"],
  "customer_policy": "all_identified",
  "clarifications": []
}
```

Unknown IDs, unapproved combinations, out-of-range values, unexpected properties and missing required formulas are rejected before a fact query runs.

For compatibility with observed Agent output, the validator also accepts the following
equivalent lever representation and converts it to the canonical object before schema
validation:

```json
"levers": [
  {
    "id": "minimum_contract_duration",
    "baseline_months": 36,
    "target_months": 24
  }
]
```

Only those exact fields are accepted. Duplicate IDs or additional fields are rejected.

## Explanation call

The explanation Agent receives:

- Validated plan.
- Locked result and SHA-256 digest.
- Relevant metric definitions.
- Relevant formula definitions.
- Assumptions, limitations and quality findings.

It is instructed not to recalculate or introduce numbers. A numeric drift guard compares numbers in its prose with numbers in the locked contract and rejects unsupported numbers.

## Existing Agent configuration

The runtime uses the Agent configured by `EA_AGENT_NAME`, defaulting to `CPS_DB.CPS_CPSBIAPOC_BR.EA_MODEL_TEST`. Local `.github/agents` files do not automatically configure this deployed Cortex Agent. The Snowflake Agent object must independently have appropriate response instructions and read-only tools.
