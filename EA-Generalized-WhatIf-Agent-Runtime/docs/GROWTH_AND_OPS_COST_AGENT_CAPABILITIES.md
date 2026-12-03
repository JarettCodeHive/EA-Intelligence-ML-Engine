# Growth and Operation Cost Agent Capabilities

## Agent overview

```mermaid
flowchart TB
    Q[Business what-if question]

    Q --> G[Growth Agent]
    Q --> O[Operation Cost Agent]

    G --> G1[Historical Growth baseline]
    G --> G2[Future Growth scenarios]
    G --> G3[Driver and uncertainty analysis]
    G --> G4[Long-term TCV outlook]

    O --> O1[Cost-to-serve baseline]
    O --> O2[IBA cost tier]
    O --> O3[BPLO White Glove cost tier]
    O --> O4[Cost scenarios and break-even]
```

## Growth Agent

```mermaid
flowchart LR
    Q[Growth question] --> I[Interpret business scenario]

    I --> D[Company data]
    I --> E[External context when requested]
    I --> A[User or clearly labelled modeling inputs]

    D --> F[Build Growth baseline]
    E --> F
    A --> F

    F --> M{Select analysis method}

    M --> S1[Scenario Analysis]
    M --> S2[Sensitivity Analysis]
    M --> S3[Monte Carlo Simulation]
    M --> S4[Stress Testing]

    S1 --> R[Growth results]
    S2 --> R
    S3 --> R
    S4 --> R

    R --> O1[Customer count and size]
    R --> O2[Contract duration and renewal]
    R --> O3[Annual Growth and TCV]
    R --> O4[Up to 10-year forecast]
    R --> O5[Strategic business interpretation]
```

### Growth Agent at a glance

| Area | Capability |
|---|---|
| Historical analysis | Customer count, customer size, bookings, contract duration, renewal inputs and Growth baseline |
| Scenario analysis | Baseline, downside, expected and upside cases |
| Driver analysis | One-way and two-way sensitivity, driver ranking and break-even |
| Uncertainty | Monte Carlo ranges, percentiles and probability-based results |
| Resilience | Moderate, severe and exploratory stress tests |
| Long-term analysis | Annual and cumulative TCV projections for up to ten years |
| Contract-term analysis | Separates minimum term, observed average duration and predicted term mix |
| Business interpretation | CEO, Product Manager, Business Strategist and Financial Analyst perspectives |

## Operation Cost Agent

```mermaid
flowchart LR
    Q[Operation Cost question] --> D[Retrieve customer count and TCV]
    D --> C[Apply governed cost constants]

    C --> I[IBA]
    C --> B[BPLO White Glove]

    I --> F1[Cases]
    I --> F2[People required]
    I --> F3[People and non-people cost]

    B --> F4[Cases]
    B --> F5[People required]
    B --> F6[People and non-people cost]

    F1 --> R[Operation Cost results]
    F2 --> R
    F3 --> R
    F4 --> R
    F5 --> R
    F6 --> R

    R --> O1[Operation Cost percent of TCV]
    R --> O2[Number of cases]
    R --> O3[People count]
    R --> O4[Cost per case and person]
```

### Operation Cost Agent at a glance

| Area | Capability |
|---|---|
| Cost tiers | IBA and BPLO White Glove, separately and side by side |
| Baseline | Cases, people requirement, people cost, total Operation Cost and cost ratios |
| What-if analysis | Customer count, cases per customer, productivity, people cost, overhead ratio, TCV and contract term |
| Contract-term analysis | Conservative and full-impact cost readings |
| Driver analysis | Sensitivity ranking for Operation Cost impact |
| Break-even | Required productivity, people cost, TCV or customer level to meet a cost target |
| Time-window handling | Aligns quarterly cost with the same multi-quarter TCV window |
| Validation | Checks the complete cost chain and scenario direction before reporting |

## How the Agents differ

```mermaid
flowchart TD
    B[Same governed company baseline]

    B --> G[Growth Agent]
    B --> O[Operation Cost Agent]

    G --> GQ[How could the scenario affect customers, value, Growth and long-term TCV?]
    O --> OQ[How could the scenario affect cases, staffing and cost to serve?]

    GQ --> GR[Growth and TCV view]
    OQ --> OR[Operation Cost view]

    GR --> C[Combined business understanding]
    OR --> C
```

| Growth Agent | Operation Cost Agent |
|---|---|
| Measures commercial Growth and long-term value | Measures operational cost to serve |
| Analyzes customer count, customer size, duration and renewal | Analyzes cases, productivity, staffing and cost rates |
| Supports scenario, sensitivity, Monte Carlo and stress analysis | Supports baseline, what-if, sensitivity and break-even analysis |
| Can produce annual and ten-year TCV views | Produces IBA and BPLO White Glove cost views |
| Explains strategic upside, downside and uncertainty | Explains operational effort, staffing and cost efficiency |

## Example: minimum-term change

```mermaid
flowchart LR
    Q[Minimum term changes from 3 years to 1 year]

    Q --> G[Growth Agent]
    Q --> O[Operation Cost Agent]

    G --> G1[Estimate future term mix]
    G1 --> G2[Analyze customer, Growth and TCV impact]

    O --> O1[Translate shorter term into more contract events]
    O1 --> O2[Calculate cases, people and cost impact]

    G2 --> R[Commercial impact]
    O2 --> R2[Operational impact]
```
