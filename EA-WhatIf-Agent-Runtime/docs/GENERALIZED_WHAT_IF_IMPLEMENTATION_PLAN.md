# Generalized EA What-If Implementation Plan

## 1. Objective

Generalize `EA-WhatIf-Agent-Runtime` so it is not tied to the current three-year-to-one-year scenario.

The application should accept a natural-language what-if question, use the existing Snowflake Cortex Agent to interpret it, select approved calculations from external registries, execute those calculations against governed Snowflake data, and explain the locked results.

The initial validated scope remains:

- Lens: Growth.
- Lever: minimum contract duration.
- Metrics: number of customers and customer size.
- Initial question: reduce the minimum duration from three years to one year.

The design should also allow other source and target durations, such as three years to two years, without adding duration-specific Python code.

## 2. Core principles

1. Snowflake remains the source of observed data.
2. The Cortex Agent interprets questions and selects approved capabilities.
3. Formulas are stored outside the Python implementation in a versioned registry.
4. The Agent may select a formula ID, but it may not invent or modify formulas.
5. A deterministic calculation engine executes the selected formula.
6. Numerical results are locked before the Agent explains them.
7. Unsupported questions or missing evidence produce `unavailable`, not invented values.
8. Raw customer-level data is not sent to the Agent.
9. The initial implementation remains read-only in Snowflake.

## 3. Target runtime flow

```text
Natural-language what-if question
              |
              v
Existing Cortex Agent: question interpretation
              |
              v
Structured scenario plan
  - lens
  - metrics
  - levers
  - filters
  - requested source and target values
  - selected formula IDs
              |
              v
Application validates the plan against approved registries
              |
              v
Snowflake executes governed aggregate SELECT queries
              |
              v
Deterministic formula engine executes approved formulas
              |
              v
Locked result contract with evidence classifications
              |
              v
Existing Cortex Agent: business-language explanation
              |
              v
UI displays numbers, explanation, assumptions and limitations
```

## 4. Important Agent boundary

The Cortex Agent can decide which approved formula is applicable, but it should not directly calculate financial results.

For example, the Agent may return:

```json
{
  "scenario_type": "contract_duration_change",
  "lens": "growth",
  "source_duration_months": 36,
  "target_duration_months": 24,
  "metrics": ["number_of_customers", "customer_size"],
  "formula_ids": ["contract_value_normalization_v1"],
  "filters": {}
}
```

The application must reject:

- Unknown formula IDs.
- Unknown metrics, filters or levers.
- Formula parameters outside approved ranges.
- Missing required inputs.
- Agent-generated SQL or executable Python.

This provides flexibility without allowing uncontrolled LLM calculations.

## 5. Proposed registries

The registries should initially be version-controlled YAML or JSON files. They can later move to governed Snowflake configuration tables without changing the runtime contracts.

### 5.1 Metric registry

Defines each approved business metric.

Example information:

```yaml
id: customer_size
version: 1
label: Customer Size
definition: Average eligible TCV per distinct eligible customer
unit: USD per customer
required_aggregates:
  - total_tcv_usd
  - customer_count
evidence_type: calculated
owner: EA Finance
approval_status: provisional
```

### 5.2 Lever registry

Defines the changes users may request.

Example information:

```yaml
id: minimum_contract_duration
label: Minimum Contract Duration
data_type: integer
unit: months
minimum: 1
maximum: 120
supported_lenses:
  - growth
approval_status: approved
```

### 5.3 Filter registry

Maps user-facing filter names to approved Snowflake columns and operators.

It should define:

- Filter ID.
- Snowflake column.
- Data type.
- Allowed operators.
- Allowed or discoverable values.
- Whether the filter is required.

The Agent selects filter IDs and values. The application compiles them into bound SQL parameters.

### 5.4 Formula registry

Stores formulas independently from Python scenario handlers.

Each formula should contain:

- Stable formula ID and version.
- Business description.
- Applicable lenses, metrics and levers.
- Required inputs.
- Expression using a restricted calculation language.
- Output unit.
- Null and zero-denominator behavior.
- Valid parameter ranges.
- Evidence classification.
- Business owner and approval status.
- Effective date and deprecation status.

Example:

```yaml
id: contract_value_normalization_v1
version: 1
description: Normalize contract value to a requested target duration
applies_to:
  lens: growth
  lever: minimum_contract_duration
required_inputs:
  - contract_value_usd
  - contract_days
  - target_days
expression: contract_value_usd / contract_days * target_days
output_unit: USD
evidence_type: calculated
approval_status: provisional
```

The runtime must use a safe expression evaluator or a small approved operation set. It must not use unrestricted `eval()`.

### 5.5 Scenario capability registry

Defines which combinations are currently supported.

Example:

```yaml
id: growth_contract_duration
lens: growth
lever: minimum_contract_duration
supported_metrics:
  - number_of_customers
  - customer_size
allowed_formula_ids:
  - contract_value_normalization_v1
query_id: growth_contract_duration_baseline_v1
```

This registry prevents the Agent from combining individually valid components in an unapproved way.

### 5.6 Query registry

Maps approved query IDs to parameterized SQL templates.

SQL remains in separate `.sql` files because it is easier to review and test than LLM-generated SQL. Queries should perform filtering and aggregation in Snowflake and return only the small input set required by the calculation engine.

## 6. Structured Agent planning contract

The existing Cortex Agent should first be used as a planner.

It receives:

- The user's question.
- A compact description of registered capabilities.
- Approved lenses, metrics, levers and filters.
- Instructions to return JSON only.

It returns a structured plan containing:

```json
{
  "status": "supported",
  "scenario_capability_id": "growth_contract_duration",
  "lens": "growth",
  "metrics": ["number_of_customers", "customer_size"],
  "levers": {
    "minimum_contract_duration": {
      "baseline_months": 36,
      "target_months": 12
    }
  },
  "filters": {},
  "formula_ids": ["contract_value_normalization_v1"],
  "clarifications": []
}
```

If the question cannot be mapped safely, it should return:

```json
{
  "status": "unsupported",
  "reason": "No approved capability is registered for this requested outcome."
}
```

The application validates this response before running Snowflake queries.

## 7. Generalized data retrieval

The current implementation uses scenario-specific baseline and quality SQL. The generalized design should retain reviewed SQL templates but remove one-year-specific naming and constants.

For the contract-duration capability, the query inputs should include:

- Baseline duration.
- Target duration.
- Approved customer policy.
- Approved filters.
- Configured customer, TCV and ACV columns.

The queries should return:

- Eligible customer count.
- Total and average TCV.
- Total and average ACV.
- Contract-day coverage.
- Duration distribution.
- Relevant data-quality counts.
- Historical evidence for the requested target duration.

The SQL must continue to use only read-only `SELECT` statements and bound values.

## 8. Deterministic formula execution

After Snowflake returns aggregate inputs:

1. Load the selected formula definition by ID and version.
2. Confirm that the formula is approved for the selected capability.
3. Verify all required inputs and units.
4. Verify parameter ranges.
5. Execute the formula using the safe calculation engine.
6. Apply documented null and zero-denominator policies.
7. Record formula ID, version and inputs in the result provenance.

The engine should never ask the LLM to perform the final arithmetic.

Behavioral changes require separate evidence. For example, changing contract duration can mechanically normalize value, but it cannot by itself determine how many additional customers will buy. Customer-count change must come from one of:

- An approved explicit assumption.
- A validated statistical method.
- A validated ML model.
- Otherwise, `unavailable`.

## 9. Locked result contract

The calculation stage should produce a consistent result independent of the question wording.

Example structure:

```json
{
  "scenario": {},
  "filters": {},
  "baseline": {},
  "scenario_result": {},
  "deltas": {},
  "formula_provenance": [
    {
      "formula_id": "contract_value_normalization_v1",
      "version": 1
    }
  ],
  "evidence_classification": {},
  "assumptions": [],
  "limitations": [],
  "data_quality": {},
  "status": "complete"
}
```

The supported evidence classifications remain:

- `observed`
- `calculated`
- `assumption_based`
- `predicted`
- `statistical_extrapolation`
- `qualitative`
- `unavailable`

## 10. Agent explanation stage

After the numerical contract is locked, the same Cortex Agent can be called again for explanation.

The explanation request should include:

- Original question.
- Validated scenario plan.
- Locked result contract.
- Metric and formula descriptions from the registries.
- Assumptions, limitations and quality warnings.

The Agent must be instructed to:

- Use the supplied values exactly.
- Not recalculate or replace values.
- Explain the selected formula in plain language.
- Distinguish observed, calculated, assumed and predicted results.
- State when a requested result is unavailable.
- Explain only the requested lens and metrics.

## 11. UI flow

The UI should render structured data rather than parsing numbers from Agent prose.

For each requested metric, display:

1. Baseline value.
2. Scenario value.
3. Absolute and percentage delta where valid.
4. Evidence classification.
5. Formula name and version when calculated.

Below the numbers, display:

- Agent explanation.
- Assumptions.
- Limitations.
- Data-quality warnings.
- Unsupported or unavailable metrics.

If the planning or explanation Agent fails, the application should still show any successfully calculated structured results.

## 12. Phase-wise implementation

### Phase 1: Confirm contracts and governance

- Confirm the initial Growth capability and metric definitions.
- Confirm TCV, ACV, customer and duration mappings.
- Confirm approved customer policies and filters.
- Agree on formula ownership, approval and versioning.
- Finalize Agent plan and locked-result JSON schemas.

### Phase 2: Introduce external registries

- Add metric, lever, filter, formula, query and capability registries.
- Move duration-specific formula definitions out of Python.
- Add schema validation and registry version checks.
- Keep only approved entries enabled.

### Phase 3: Implement Agent planning

- Send the question and capability catalogue to the existing Cortex Agent.
- Require a structured JSON plan.
- Validate all returned IDs, values and ranges.
- Return unsupported or request clarification when validation fails.

### Phase 4: Generalize Snowflake retrieval

- Replace one-year-specific field names with target-duration terminology.
- Parameterize baseline and target durations.
- Retain reviewed aggregate SQL and bound filters.
- Return generalized quality and historical-evidence summaries.

### Phase 5: Implement safe formula execution

- Load approved formulas from the registry.
- Evaluate them through a restricted engine.
- Validate units, inputs, ranges and null behavior.
- Record formula provenance in every result.

### Phase 6: Lock results and generate explanation

- Produce the governed result contract.
- Prevent further numerical modification.
- Call the existing Cortex Agent with the locked result.
- Validate that the response does not introduce unsupported numbers.

### Phase 7: Integrate the UI

- Display structured numbers before prose.
- Add evidence and formula-version labels.
- Display the Agent explanation, assumptions and warnings.
- Preserve numerical output when Agent explanation is unavailable.

### Phase 8: Test and validate

- Test one-year and two-year target durations without code changes.
- Test unsupported lenses, metrics, levers and formulas.
- Test invalid Agent-selected IDs and parameter ranges.
- Test missing data, zero denominators and inconsistent durations.
- Confirm all Snowflake operations are read-only.
- Compare Agent explanations with locked results to detect numeric drift.

### Phase 9: Add further capabilities

For each new what-if category:

- Add or approve registry entries.
- Add reviewed aggregate SQL if new inputs are required.
- Add statistical or ML models only where predictive evidence is required.
- Add capability-specific tests.

Adding a registry entry is sufficient only when existing query inputs and calculation operations already support the scenario. New data requirements or new prediction methods will still require reviewed implementation work.

## 13. Proposed repository additions

The following structure is proposed for later implementation. It is not created as part of this planning document.

```text
EA-WhatIf-Agent-Runtime/
├── config/
│   ├── metrics.yaml
│   ├── levers.yaml
│   ├── filters.yaml
│   ├── formulas.yaml
│   ├── capabilities.yaml
│   └── queries.yaml
├── sql/
│   └── generalized aggregate query templates
├── src/ea_whatif/
│   ├── planning/
│   │   ├── agent_planner.py
│   │   └── plan_validator.py
│   ├── registry/
│   │   ├── loader.py
│   │   └── schemas.py
│   ├── calculation/
│   │   ├── safe_evaluator.py
│   │   └── result_builder.py
│   ├── explanation/
│   │   └── agent_explainer.py
│   └── orchestration/
│       └── what_if_orchestrator.py
└── tests/
```

## 14. Decisions still required

1. Should registry files remain in source control or move to Snowflake tables after the proof of concept?
2. Who approves and versions formulas?
3. Which formula-expression format should be used?
4. Which Agent model and configuration should perform planning and explanation?
5. Should planning and explanation use the same Agent object or separate Agent configurations?
6. Which filters and customer policy are approved for the initial Growth capability?
7. What is the authoritative definition of TCV, ACV, customer and contract duration?
8. Which behavioral outputs may use assumptions, and which require validated models?
9. What should the UI do when the Agent identifies a valid question but no approved formula or model exists?

## 15. Initial success criteria

The generalized proof of concept is successful when:

- The one-year and two-year versions of the Growth term scenario run without duration-specific code changes.
- The Agent selects only approved capability and formula IDs.
- All arithmetic is executed deterministically outside the LLM.
- Snowflake queries remain read-only and aggregate at source.
- Results include formula provenance and evidence classifications.
- Unsupported numeric outcomes are marked unavailable.
- The final Agent explanation matches the locked numerical result.
