# Client Clarification Questions

The following questions consolidate the outstanding business, data, modeling and runtime decisions that should be clarified before implementation.

## 1. How should filters be defined and selected?

### Question for the client

Which filters must the EA application support—for example, fiscal period, segment, geography, customer, deal and product? Should filters come from a fixed approved catalogue, or may the AI dynamically identify filters from the user's question?

### Explanation

This determines how the application interprets a question and queries Snowflake.

The recommended approach is:

- The client approves the available filters.
- The AI selects the relevant filters and values from the question.
- The AI cannot create filters that do not exist in the approved data model.

For example, the AI may interpret "Federal customers in FY26" as:

```text
Segment = Federal
Fiscal Year = FY26
```

However, it should not invent a filter if the corresponding Snowflake column or business definition does not exist.

## 2. What should each business lens contain?

### Question for the client

Could you define the purpose, required metrics and expected outputs for each business lens, particularly Sustainability? Must every lens produce a numerical result, or may a lens return qualitative analysis or `Not available` when the required data or calculation is unavailable?

### Explanation

We need a clear contract for:

- Growth.
- Sustainability.
- Customer Value/CVI.
- Operations Cost.

Sustainability could mean discounts, credits, concessions, price protection and commercial viability, but this needs confirmation.

The answer will determine:

- Which data each agent needs.
- Which calculations must be implemented.
- Which results appear in the UI.
- Whether qualitative or unavailable results are acceptable.

## 3. How should levers be defined and governed?

### Question for the client

Which business levers must the application support, and should the AI only select from an approved lever catalogue or also propose new levers? For every approved lever, could you provide the valid minimum, maximum and default values, and confirm whether AI-proposed values or ranges require user approval?

### Explanation

This establishes whether levers are controlled business inputs or freely generated AI suggestions.

The recommended approach is:

- Maintain an approved lever catalogue.
- Let the AI identify relevant levers from the user's question.
- Allow the AI to recommend a range when permitted.
- Require user confirmation before using an AI-proposed value.
- Prevent values outside approved boundaries.

For example:

```text
Lever: Contract term
Minimum: 1 year
Maximum: 10 years
Default: 5 years
AI recommendation: 3 years
Requires user approval: Yes
```

## 4. What are the approved formulas and sources for calculations?

### Question for the client

Could you provide the approved baseline and scenario-impact formulas for each lens, including the definition of inputs such as "average dollars per customer"? Please also confirm whether formulas will be maintained in the knowledge base or another governed source, and define the preferred source hierarchy for lever-to-outcome relationships: approved formulas, historical analysis, business rules, user assumptions or machine-learning models.

### Explanation

This determines where every numerical value comes from.

We need to distinguish:

- A baseline formula that calculates the current position.
- A scenario formula that calculates the effect of a change.
- A predictive model that estimates an uncertain future outcome.
- A user assumption used when no validated relationship exists.

The knowledge base may contain documentation about formulas, but executable calculations should normally be implemented as governed calculation tools. The AI can locate and select the approved formula, but it should not reinterpret financial arithmetic differently on every run.

## 5. Which results are predictive, and how should results be classified?

### Question for the client

Which outputs are expected to be predictive? Where validated predictive evidence is unavailable, may the application use descriptive analysis, deterministic calculations or user-approved assumptions? Please confirm how results should be labelled—observed, calculated, assumption-based, predicted, qualitative or unavailable—and what disclaimers are required for non-causal or assumption-based results.

### Explanation

Not every result produced by the application will have the same level of evidence.

| Result | Meaning |
| --- | --- |
| Observed | Directly retrieved from historical data |
| Calculated | Produced using an approved formula |
| Assumption-based | Depends on a user- or AI-proposed assumption |
| Predicted | Produced by a validated machine-learning model |
| Qualitative | Business analysis without a numeric value |
| Unavailable | Required data, formula or model does not exist |

This classification prevents an AI suggestion from being presented as a validated prediction.

## 6. How should machine-learning models be governed?

### Question for the client

For outputs that use machine learning, how frequently should models be retrained, and what should happen when a scenario falls outside a model's supported population, input range or training history?

### Explanation

A machine-learning model should only be used for scenarios it was designed and validated to handle.

For an unsupported scenario, the application could:

- Refuse to generate a prediction.
- Return `Not available`.
- Fall back to an approved deterministic calculation.
- Use a user-approved assumption.
- Show a prediction with a prominent out-of-range warning.

The client should confirm which behavior is acceptable and who approves retrained models.

## 7. How do business metrics map to Snowflake data?

### Question for the client

Can the client provide a mapping between each business metric, filter and lever and its corresponding Snowflake source, including the database, schema, view, column, calculation grain and business owner? Please also identify any required data that is not available in Snowflake.

### Explanation

The agent needs to understand where every metric comes from.

An expected mapping would look like:

| Business item | Snowflake source | Grain | Owner |
| --- | --- | --- | --- |
| Bookings TCV | Approved bookings view | Customer × quarter | Finance |
| Renewal rate | Subscription view | Subscription × quarter | Renewals team |
| Effective discount | Pricing view | Deal | Pricing team |
| Cost per case | Not currently available | Quarterly average | Operations |

Without this mapping, AI-generated queries could use the wrong table, join or aggregation.

## 8. Which runtime platform and permissions are approved?

### Question for the client

Which runtime platform should power the deployed agents: Snowflake Cortex Agents, GitHub Copilot SDK or another enterprise AI service? If Cortex Agents are preferred, are they available in the target Snowflake account and region, and does the team have permission to create, configure and invoke agent objects and their required tools?

### Explanation

VS Code Copilot can help develop the agents, but the Streamlit application requires a programmatically callable runtime.

This decision determines:

- How Streamlit invokes the agent.
- How the agent authenticates.
- How it accesses Snowflake.
- Where prompts and tools are configured.
- What permissions and licenses are required.
- How local testing and production deployment will work.

If Cortex Agents are selected, we need confirmation of:

- Account and regional availability.
- Agent-creation privileges.
- Cortex Agent user permissions.
- Semantic-view support.
- Development and production environments.
- Required warehouse and compute resources.

## Short Client-Meeting Version

1. Which filters must the application support, and should the AI select only from an approved filter catalogue?
2. What should each business lens contain, particularly Sustainability, and must every lens return a number?
3. Which levers are approved, what are their valid ranges, and may the AI propose lever values or new levers?
4. What are the approved baseline and scenario formulas, and what is the source hierarchy for lever-to-outcome relationships?
5. Which outputs are predictive, and how should observed, calculated, assumption-based, qualitative and unavailable results be labelled?
6. How should machine-learning retraining and unsupported or out-of-range scenarios be handled?
7. Can the client provide the mapping between business metrics, filters and levers and their Snowflake sources?
8. Which runtime platform and permissions are approved for the deployed agents?
