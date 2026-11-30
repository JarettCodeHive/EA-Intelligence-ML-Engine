# Model-First What-If Analysis with Assumption Fallback

## Purpose

The long-term approach combines predictive machine-learning models with assumption-based what-if analysis.

For each question, the solution first checks whether an approved trained model can reliably answer the requested scenario. If no suitable model is available, the solution uses the existing governed assumption and sensitivity approach and clearly labels the result as assumption-based.

This allows the application to improve as predictive models are added without discarding the current calculation, Monte Carlo and explanation capabilities.

## Combined approach

```mermaid
flowchart TD
    A[Business user asks a what-if question] --> B[AI Agent creates a structured scenario plan]
    B --> C[Application validates lens, metrics, lever and filters]
    C --> D[Snowflake calculates the observed baseline]
    D --> E{Is an approved predictive model eligible?}

    E -- Yes --> F[Prepare the model's required features]
    F --> G[Run the trained model]
    G --> H{Does the prediction pass quality checks?}
    H -- Yes --> I[Return model prediction]
    H -- No --> J[Use governed fallback]

    E -- No --> J
    J --> K[Apply approved assumption profile]
    K --> L[Run sensitivity or Monte Carlo analysis]

    I --> M[Lock numbers and record evidence]
    L --> M
    M --> N[AI Agent explains the result]
    N --> O[UI shows baseline, result, method and limitations]
```

## How model selection should work

The AI Agent interprets the question and proposes the most relevant model capability. It should not independently decide that a model is safe to use.

The application validates the proposal against a governed **model registry**. Each registered model should describe:

- The lens, metrics and levers it supports.
- The required input fields and data preparation.
- The population, filters and scenario ranges on which it is valid.
- The model version, owner, approval status and deployment location.
- Its evaluation results and minimum acceptable quality thresholds.
- How to detect missing inputs or scenarios outside its supported range.

For example, a customer-count model trained only on contract durations between 24 and 60 months must not be used to predict a 12-month scenario unless that use has been explicitly validated.

## Decision flow

1. The Agent converts the user's question into a structured plan.
2. Snowflake calculates the observed baseline for the selected population.
3. The application searches the model registry for an approved model matching the requested lens, metric, lever and filters.
4. The application confirms that all required features are available and that the scenario is within the model's supported range.
5. If the model is eligible and its output passes quality checks, the result is labelled **predicted**.
6. If the model is missing, unsuitable, out of range or fails its checks, the application uses the approved assumption profile and Monte Carlo sensitivity analysis.
7. A fallback result is labelled **assumption-based**, never predicted.
8. The numerical result is locked and the Agent explains the outcome, method, evidence and limitations.

## Result shown to the user

The UI should make the selected route visible:

| Route | Label | Information displayed |
|---|---|---|
| Approved trained model | Predicted | Model name/version, prediction, range or confidence information, supported population and limitations |
| Assumption fallback | Assumption-based | Selected assumption, sensitivity cases, Monte Carlo range and lack of historical validation |
| Neither route is available | Unavailable | Missing data or capability and the reason no numerical result can be produced |

The observed baseline remains separate from both routes and continues to come from governed Snowflake aggregates.

## Recommended implementation stages

1. Add a model registry and a deterministic eligibility validator.
2. Integrate one approved model for one Growth metric as a proof of concept.
3. Add feature preparation, prediction quality checks and model provenance to the locked result.
4. Preserve the current assumption and Monte Carlo workflow as the automatic fallback.
5. Extend the registry with additional approved models for other lenses and metrics.

## Important principle

The Agent helps understand the question and proposes a route. Governed application logic decides whether a trained model is actually eligible. A predictive result must never be silently replaced by an assumption, and an assumption-based result must never be presented as an ML prediction.
