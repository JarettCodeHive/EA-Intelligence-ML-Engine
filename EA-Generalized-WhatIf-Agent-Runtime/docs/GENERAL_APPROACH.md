# EA Generalized What-If Solution — General Approach

## 1. Purpose

The EA Generalized What-If solution is designed to answer business questions such as:

> What happens to Growth if the minimum contract duration changes from three years to two years?

The solution combines:

- Existing EA data in Snowflake.
- Approved business definitions and calculation rules.
- A Snowflake Cortex Agent that understands the question and explains the result.

The key principle is that AI helps interpret and explain the analysis, while governed data and approved calculations produce the numerical results.

## 2. End-to-end flow

```mermaid
flowchart LR
    A[1. Business user asks a what-if question] --> B[2. AI Agent interprets the question]
    B --> C[3. Application validates approved metrics, levers and formulas]
    C --> D[4. Snowflake calculates the baseline]
    D --> E[5. Approved formula calculates the scenario]
    E --> F[6. Numerical result is locked]
    F --> G[7. AI Agent explains the result]
    G --> H[8. Application displays numbers and explanation]
```

The Agent is used twice:

1. To understand and structure the business question.
2. To explain the completed numerical result in plain language.

It does not independently invent formulas or financial results.

## 3. Example scenario

The initial scenario focuses on the Growth lens:

> What if the minimum contract duration is reduced from three years to one year or two years?

The first two Growth measures are:

- Number of customers.
- Customer size.

For example, assume the average three-year contract value per customer is $3,000.

For a two-year target duration, the approved normalization calculation produces:

```text
$3,000 ÷ 36 months × 24 months = $2,000
```

This means:

- Three-year committed value per customer: $3,000.
- Two-year committed value per customer: $2,000.
- Annualized value in both cases: $1,000.

The shorter commitment reduces the total committed contract value, but it does not automatically mean that annual customer value has decreased.

## 4. How a question is processed

```mermaid
sequenceDiagram
    participant User as Business User
    participant Agent as Cortex Agent
    participant App as What-If Application
    participant Data as Snowflake

    User->>Agent: Submit what-if question
    Agent->>App: Return structured scenario plan
    App->>App: Validate against approved definitions
    App->>Data: Request filtered baseline totals
    Data-->>App: Return aggregated results
    App->>App: Apply approved calculation
    App->>App: Lock numerical result
    App->>Agent: Request plain-language explanation
    Agent-->>App: Return grounded explanation
    App-->>User: Show numbers, evidence and explanation
```

### Step 1: Understand the question

The Agent identifies:

- The business lens.
- The requested measures.
- The lever being changed.
- The baseline and proposed values.
- Any requested filters.

For the initial scenario, it identifies Growth, contract duration, number of customers and customer size.

### Step 2: Validate the request

The application checks that the requested items are approved and supported.

If the Agent proposes an unknown formula, unsupported metric or invalid lever value, the request is stopped before data is queried.

### Step 3: Calculate the baseline

Snowflake applies the approved population and filters and returns only summarized information, such as:

- Eligible customer count.
- Total and average contract value.
- Average annualized value.
- Data-quality findings.
- Availability of historical examples for the requested duration.

The application does not download millions of detailed customer records.

### Step 4: Calculate the scenario

The application uses an approved formula selected from a controlled registry.

The formula is stored separately from the application logic so it can be reviewed, versioned and updated through a governed process.

### Step 5: Lock the result

Once calculated, the numerical result is locked before it is sent back to the Agent.

This prevents the explanation stage from changing the baseline, scenario value or difference.

### Step 6: Explain and display

The Agent explains:

- What changed.
- Why the value increased or decreased.
- Which calculation was used.
- Which values are observed or calculated.
- Which assumptions and limitations apply.

The application displays the numerical results first and the Agent explanation below them.

## 5. Responsibilities by component

```mermaid
flowchart TB
    Q[Business Question]

    Q --> A[AI Agent]
    Q --> S[Scenario Application]

    A --> A1[Understand the question]
    A --> A2[Select approved capability]
    A --> A3[Explain final result]

    S --> S1[Validate Agent selection]
    S --> S2[Request Snowflake aggregates]
    S --> S3[Apply approved formula]
    S --> S4[Lock and classify results]

    S2 --> D[Snowflake Data]
    S3 --> R[Business Registries]
```

| Component | Primary responsibility |
|---|---|
| Business user | Provides the what-if question and any explicit assumptions |
| Cortex Agent | Interprets the question and explains the final result |
| What-If application | Validates the request and controls the workflow |
| Snowflake | Filters and aggregates the approved EA data |
| Business registries | Store approved metrics, levers, filters, formulas and capabilities |
| Formula engine | Executes only the selected approved calculation |
| UI | Displays numbers, evidence, explanation and limitations |

## 6. Governance and safeguards

The solution includes the following safeguards:

- The Agent cannot create or execute its own formula.
- The Agent cannot generate unrestricted SQL.
- Only approved filters and business capabilities are accepted.
- Snowflake queries are read-only.
- Filter values are passed safely to Snowflake.
- Raw customer records are not sent to the Agent.
- Numerical results are locked before explanation.
- The final explanation is checked for unsupported numbers.
- Missing predictive evidence is never silently described as a prediction. Where configured, the application may use a registry-approved sensitivity assumption and label it clearly as assumption-based; otherwise it displays `Unavailable`.
- Every result records which data query, formula version and registry version were used.

## 7. Result classifications

Every important output is labelled so the user understands its source.

| Classification | Meaning |
|---|---|
| Observed | Directly obtained from the selected Snowflake data |
| Calculated | Produced by an approved deterministic formula |
| Assumption-based | Produced using an explicit business or testing assumption |
| Predicted | Produced by a validated predictive model |
| Unavailable | Required data, formula, assumption or model is not available |

For example, shortening contract duration can calculate a normalized contract value. It cannot automatically predict how many new customers will purchase the offering.

Without a predictive model, customer-count impact can be shown using an approved sensitivity profile. The current POC displays downside, neutral, moderate and upside cases and clearly labels them assumption-based. If the fallback profile is disabled or unavailable, customer-count impact is shown as unavailable.

## 8. Current scope

The implemented proof of concept currently supports:

- Growth lens.
- Minimum contract-duration lever.
- Number of customers.
- Customer size.
- Different source and target durations, including three years to one year and three years to two years.
- Approved fiscal, geography and product filters.
- Three customer inclusion policies.
- Optional explicit percentage assumptions, clearly labelled as assumption-based.

## 9. What the current solution does not claim

The current implementation does not automatically establish:

- Customer acquisition caused by shorter contracts.
- Renewal or churn improvement.
- Pricing elasticity.
- Profit or operating-cost impact.
- Sustainability impact.
- Causal business outcomes.

These require additional data, approved rules, statistical evidence or validated predictive models.

### Monte Carlo sensitivity

When the approved default customer-count profile is used, the application also runs a reproducible Monte Carlo simulation. It shows a range of possible customer counts using P10, P50, mean and P90 values, plus the probability of exceeding the baseline. This communicates uncertainty more clearly than one assumption, but it remains assumption-based and is not an ML prediction.

## 10. How the solution expands

```mermaid
flowchart LR
    A[New business question] --> B{Existing approved capability?}
    B -- Yes --> C[Use current workflow]
    B -- No --> D[Define required metric and lever]
    D --> E[Confirm Snowflake data]
    E --> F[Approve formula or predictive model]
    F --> G[Register and test capability]
    G --> C
```

A new duration, such as 18 months instead of 12 or 24 months, can use the existing capability because the duration is a parameter.

A new business area, such as Discounting or Ops Cost, requires:

1. Agreed metric definitions.
2. Confirmed Snowflake sources.
3. Approved filters and levers.
4. An approved formula, statistical method or ML model.
5. Validation tests.
6. Registration as a supported capability.

This approach allows controlled expansion without allowing the Agent to invent unsupported business logic.

## 11. User interface

The Streamlit interface displays:

1. The original question.
2. Baseline values.
3. Scenario values.
4. Absolute and percentage changes.
5. Evidence classifications.
6. Annualized comparison.
7. Agent explanation.
8. Assumptions and limitations.
9. Data-quality warnings.
10. Formula and query provenance.

If the Agent explanation is unavailable, the successfully calculated numerical result remains available.

## 12. Production readiness items

Before production use, the client and data owners should confirm:

- Authoritative customer definition.
- TCV and ACV definitions.
- Contract-duration definition.
- Source-data grain and deduplication rules.
- Treatment of cancellations, credits, amendments and negative values.
- Approved filters and customer inclusion policies.
- Ownership and approval of formulas.
- Which outputs require predictive models.
- Production Agent permissions and authentication.
- Expected performance over the full Snowflake dataset.

## 13. Summary

The solution separates AI interpretation from numerical calculation:

```text
AI understands and explains.
Snowflake supplies observed data.
Approved formulas calculate scenario values.
The application validates, locks and governs the result.
```

This provides a flexible foundation for additional EA what-if questions while maintaining control over data, formulas, evidence and business claims.
