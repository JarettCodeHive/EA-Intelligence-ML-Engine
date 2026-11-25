# Two-Phase AI Agent and Machine Learning Approach

## Executive Summary

The proposed two-phase approach is feasible for an initial proof of concept within two weeks.

Phase 1 will deliver an AI-assisted analysis solution without introducing new machine learning models. AI agents will interpret a user's what-if question, recommend filters and levers, retrieve approved read-only Snowflake data, analyze the available evidence, and generate an HTML report.

Phase 2 will introduce validated machine learning models for predictions. The AI agents will remain responsible for interpreting questions, coordinating analytical tools, and explaining results. Machine learning models will become governed tools that provide predictions to the agents.

The Phase 1 architecture must separate question interpretation, data retrieval, numerical calculation, analysis, and presentation. With this separation, machine learning can be added later without rebuilding the complete solution.

## Proposed Architecture

### Phase 1: AI-Assisted Analysis

```text
What-if question
      |
      v
AI scenario planner
      |
      v
Structured filters, metrics, levers and applicable lenses
      |
      v
User confirmation
      |
      v
Guarded read-only Snowflake query
      |
      v
Observed data and deterministic calculations
      |
      v
Lens-specific AI analysis
      |
      v
Structured result
      |
      v
Generated HTML report
```

### Phase 2: Machine Learning Extension

```text
Structured scenario and prepared features
      |
      v
Approved machine learning model
      |
      v
Prediction, uncertainty and model metadata
      |
      v
Lens-specific AI explanation
      |
      v
The same structured result and HTML report
```

## Phase 1: AI Agent Analyzer

### Phase 1 capabilities

The initial solution can:

- Interpret one what-if question at a time.
- Identify the applicable business lenses.
- Recommend filters, metrics and levers.
- Ask the user to confirm or correct the interpretation.
- Retrieve relevant Snowflake data through read-only access.
- Calculate current baselines and approved aggregates.
- Identify historical trends, risks and trade-offs.
- Propose editable assumptions or ranges when permitted.
- Generate an HTML response across the applicable lenses.
- Display data sources, assumptions and limitations.

### What Phase 1 can reliably provide

Without predictive models or approved causal formulas, Phase 1 can reliably provide:

- Historical baselines.
- Descriptive analysis.
- Trends and comparisons.
- Correlations, clearly labelled as non-causal.
- Deterministic calculations based on approved formulas.
- User-defined scenario calculations.
- Qualitative what-if analysis.

Phase 1 must not present unsupported future outcomes as predictions. For example, it cannot reliably claim that changing a contract term will cause a particular renewal increase unless an approved rule, validated model, or client-approved assumption supports that number.

When the user supplies an assumption, such as a five percent customer increase, the application can calculate the resulting impact and label it as assumption-based.

## Snowflake Access and Query Controls

Read-only Snowflake access is appropriate for the proof of concept. However, unrestricted LLM-generated SQL should not be executed directly.

The recommended controls are:

- Use a dedicated read-only service account.
- Restrict access to approved databases, schemas and views.
- Prefer curated analytical or semantic views over raw warehouse tables.
- Permit only `SELECT` statements.
- Parse and validate generated SQL before execution.
- Block access to restricted or sensitive columns.
- Apply row limits, query timeouts and result-size limits.
- Log generated and executed queries.
- Require confirmation for expensive or unusual requests.

The preferred execution flow is:

1. The AI agent generates a structured data request.
2. The application maps the request to an approved query template where possible.
3. If text-to-SQL is required, the application validates the generated SQL.
4. The application executes the query using the read-only service account.
5. The application validates and reconciles the returned totals.
6. The verified result is supplied to the relevant lens agents.

The agents should not receive or manage Snowflake credentials directly.

## Recommended Agent Structure

The proof of concept does not require four independently deployed autonomous systems. It can use one orchestrator, four lens-specific prompts or modules, a controlled query service, a calculation service, and an HTML renderer.

| Component | Phase 1 responsibility |
| --- | --- |
| Scenario orchestrator | Interpret the question and create a structured scenario plan |
| Growth agent | Analyze customers, TCV, contract term, renewal and growth indicators |
| Sustainability agent | Analyze discounts, credits, concessions, protection rules and commercial trade-offs |
| Customer Value agent | Analyze available customer-value indicators and business conditions |
| Operations Cost agent | Analyze available case, people, process and cost information |
| Snowflake query service | Safely retrieve approved structured data |
| Calculation service | Perform factual arithmetic, aggregation and approved scenario calculations |
| HTML renderer | Present a consistent and traceable report |

All agents should receive the same locked scenario and verified data. Numerical calculations should be performed by SQL or deterministic calculation functions, while the AI agents interpret and explain the results.

## Phase 2: Introducing Machine Learning Models

Machine learning models can be added after the Phase 1 flow is operational. They will become additional analytical tools available to the AI agents.

The final solution can expose tools such as:

- Snowflake data retrieval.
- Deterministic calculation operators.
- TCV prediction model.
- Renewal prediction model.
- Discount model.
- Customer expansion model.
- Future Customer Value or Operations Cost models when suitable training data becomes available.

The AI agents will continue to:

- Interpret questions.
- Identify affected lenses and metrics.
- Create a structured scenario.
- Request the appropriate analytical capability.
- Explain results, assumptions and limitations.

The machine learning layer will:

- Prepare validated model features.
- Run approved and versioned model artifacts.
- Return predictions and uncertainty.
- Return model version and performance metadata.
- Avoid generating narrative explanations.

## Governed Model Selection

The LLM should not freely choose arbitrary models. It may identify the required analytical capability, but a governed router should validate the selection against a model registry.

Before invoking a model, the router should confirm:

- The model is approved for the requested metric.
- The requested lever is supported.
- The requested segment and population are within the model's scope.
- All required features are available.
- Scenario inputs are within supported ranges.
- Model performance satisfies the agreed acceptance threshold.

If no approved model is applicable, the solution should use an approved deterministic formula, a user-approved assumption, qualitative analysis, or mark the result as unavailable.

## Common Result Contract

Phase 1 should establish a common result format that remains valid after machine learning is introduced.

```json
{
  "metric": "renewal_rate",
  "baseline": 0.72,
  "scenario": 0.76,
  "impact": 0.04,
  "result_type": "predicted",
  "source": "renewal_model_v2",
  "confidence": {
    "lower": 0.73,
    "upper": 0.79
  },
  "assumptions": [],
  "limitations": []
}
```

The `result_type` should support:

- `observed`
- `calculated`
- `assumption_based`
- `predicted`
- `qualitative`
- `unavailable`

During Phase 1, most outputs will be observed, calculated, assumption-based, qualitative, or unavailable. During Phase 2, validated models can populate predicted results without requiring a redesign of the agents or UI.

## Two-Week Proof-of-Concept Plan

### Week 1

- Select one or two representative what-if questions.
- Confirm the approved Snowflake views and access process.
- Define the structured scenario and result schemas.
- Implement question interpretation and user confirmation.
- Implement guarded Snowflake retrieval.
- Validate baseline calculations against known totals.

### Week 2

- Add the four lens-specific analysis prompts.
- Add assumptions, limitations and result classifications.
- Generate the HTML report.
- Add source and query traceability.
- Test with a small set of approved questions.
- Prepare the end-to-end demonstration.

## Proposed Demonstration

The proof of concept should demonstrate the following flow:

1. A user enters one what-if question.
2. The AI identifies the relevant filters, levers, metrics and lenses.
3. The user confirms or corrects the interpretation.
4. The application retrieves approved read-only Snowflake data.
5. The application displays verified baseline values.
6. The lens agents provide evidence-based analysis.
7. Unsupported predictions are clearly identified as assumptions or unavailable.
8. The application generates an HTML report containing sources, assumptions and limitations.

## Feasibility and Recommendation

The two-phase approach is feasible, and machine learning models can be introduced after the AI-agent workflow is implemented.

Phase 1 should be described as an AI-assisted descriptive and scenario-analysis solution, not a predictive system. A credible two-week proof of concept should focus on one or two scenarios, a limited set of approved data views, verified baselines, controlled analysis and traceable HTML output. It should not promise validated predictions across all four lenses.

The final solution can contain both AI agents and machine learning models:

- AI agents provide interpretation, orchestration and explanation.
- Snowflake provides approved structured evidence.
- Deterministic services provide factual calculations.
- Machine learning models provide validated predictions in Phase 2.
- The HTML layer presents all results using a common, traceable format.

Designing Phase 1 around structured scenario and result contracts will allow the Phase 2 models to be integrated without rebuilding the agent workflow or presentation layer.
