# EA What-If Multi-Agent Flow

## Overview

The EA What-If solution uses a **Main Agent** to control the complete analysis flow. The Main Agent receives the user's question, understands what is being asked, selects the required specialist subagents, combines their results, and produces the final business response.

The specialist subagents focus on specific data sources or business areas:

- **AI Assistance Agent:** retrieves and analyzes approved EA data from Snowflake and applies the associated business definitions.
- **Growth Agent:** analyzes customer count, customer size, contract duration, bookings, and overall Growth impact.
- **Sustainability Agent:** analyzes the approved Sustainability measures relevant to the scenario.
- **Customer Value Agent:** analyzes the approved customer-value measures relevant to the scenario.
- **Ops Cost Agent:** analyzes operational cost and simplicity measures relevant to the scenario.

Additional specialist agents can be introduced later without changing the user-facing entry point.

## End-to-end flow

```mermaid
flowchart TD
    U[Business user asks a what-if question] --> M[Main Agent]

    M --> I[Interpret the question]
    I --> S[Identify applicable business areas and required data]

    S --> D[AI Assistance Agent]
    S --> G[Growth Agent]
    S --> SU[Sustainability Agent]
    S --> CV[Customer Value Agent]
    S --> O[Ops Cost Agent]

    D --> D1[Snowflake data and business definitions]
    G --> G1[Growth analysis]
    SU --> SU1[Sustainability analysis]
    CV --> CV1[Customer-value analysis]
    O --> O1[Operational-cost analysis]

    D1 --> C[Main Agent consolidates results]
    G1 --> C
    SU1 --> C
    CV1 --> C
    O1 --> C

    C --> V[Validate completeness and consistency]
    V --> R[Create final plain-English response]
    R --> U
```

The Main Agent calls only the subagents needed for the question. For example, a Growth-only question does not require Sustainability or Ops Cost analysis.

## Main Agent responsibilities

The Main Agent is responsible for:

1. Receiving the original user question.
2. Interpreting the requested scenario, population, timeframe and outputs.
3. Deciding which subagents are required.
4. Passing the relevant question and context to each selected subagent.
5. Receiving structured results from the subagents.
6. Identifying missing or conflicting information.
7. Combining applicable results without changing the returned source values.
8. Producing one consistent final response in the approved business format.

The Main Agent should not independently invent company data or silently replace values returned by a specialist subagent.

## Subagent interaction

```mermaid
sequenceDiagram
    actor User as Business User
    participant Main as Main Agent
    participant Data as AI Assistance Agent
    participant Growth as Growth Agent
    participant Other as Other Applicable Agents

    User->>Main: Submit what-if question
    Main->>Main: Interpret and plan the analysis
    Main->>Data: Request required EA data
    Data-->>Main: Return governed data results
    Main->>Growth: Request Growth analysis with data context
    Growth-->>Main: Return Growth metrics and explanation
    opt Additional business areas apply
        Main->>Other: Request specialist analysis
        Other-->>Main: Return specialist results
    end
    Main->>Main: Consolidate and validate results
    Main-->>User: Return final business response
```

## Example: minimum-term Growth question

For the question:

> What if the minimum term is reduced from three years to one year? What would be the impact on Growth?

The flow is:

1. The Main Agent identifies this as a Growth question.
2. It applies the approved default population, such as EA 3.0 Software customers, when the user has not specified another population.
3. The AI Assistance Agent retrieves the required Snowflake customer, bookings and contract-duration figures.
4. The Growth Agent uses the returned figures to calculate and explain the baseline, scenario and Growth impact.
5. The Main Agent checks that the response contains the required values, scope and limitations.
6. The Main Agent presents the final **Growth Analysis** response to the user.

```mermaid
flowchart LR
    Q[Minimum-term question] --> M[Main Agent]
    M --> A[AI Assistance Agent]
    A --> SF[Snowflake figures]
    SF --> G[Growth Agent]
    G --> GA[Baseline, scenario and Growth impact]
    GA --> M
    M --> F[Final Growth Analysis]
```

## Response ownership

| Component | Responsibility |
|---|---|
| Main Agent | Question interpretation, routing, consolidation and final response |
| AI Assistance Agent | Approved Snowflake data and associated business rules |
| Growth Agent | Growth-specific calculations and explanation |
| Sustainability Agent | Sustainability-specific analysis |
| Customer Value Agent | Customer-value-specific analysis |
| Ops Cost Agent | Operational-cost and simplicity analysis |

The user interacts only with the Main Agent. The specialist subagents remain behind the Main Agent and provide focused analysis as needed.

## Key principles

- Maintain one user-facing entry point through the Main Agent.
- Use specialist agents only when their business area applies.
- Pass the original question and required context without silently changing its meaning.
- Return structured results from every subagent so the Main Agent can combine them consistently.
- Preserve the figures returned by the authoritative data or specialist agent.
- Display unavailable information clearly instead of inventing values.
- Keep the final response in plain business language and the approved presentation format.
