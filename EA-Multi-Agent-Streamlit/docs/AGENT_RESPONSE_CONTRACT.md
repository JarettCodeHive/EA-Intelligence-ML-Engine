# Agent Response Contract

## Purpose

The application shows a **User-editable parameters** section before each Agent's analysis. To prefill those fields, a Cortex Agent should return the JSON structure defined below.

The application remains backward compatible with the existing Markdown responses. If an Agent does not return this JSON, its analysis is still displayed and all editable values remain blank.

## Instruction to add to the Cortex Agents

Add the following response rule to the applicable Agent's orchestration/response instructions:

```text
Return one valid JSON object and no text outside that object. The object must
contain user_editable_parameters and analysis_markdown. Use the exact parameter
keys defined in the EA Multi-Agent Streamlit response contract. Put each
parameter value in a value/unit/source object. Use null when a value is not
available; do not estimate a missing value. Put the complete business-facing
response in analysis_markdown using Markdown.
```

The Growth Agent and Operation Cost Agent should use only their respective keys listed below.

## Required top-level fields

| Field | Type | Purpose |
|---|---|---|
| `user_editable_parameters` | JSON object | Values used to prefill the editable UI fields. |
| `analysis_markdown` | String | Complete business explanation displayed below the editable section. |

Each parameter uses an object containing `value`, `unit`, and `source`. The application currently reads `value`; `unit` and `source` provide provenance and make the response contract extensible.

## Growth Agent example

```json
{
  "user_editable_parameters": {
    "number_of_customers": {
      "value": 7938,
      "unit": "customers",
      "source": "observed"
    },
    "customer_size": {
      "value": 227737.01,
      "unit": "USD per customer",
      "source": "calculated"
    },
    "term": {
      "value": 3,
      "unit": "years",
      "source": "scenario"
    },
    "renewal_rate": {
      "value": 1,
      "unit": "percentage",
      "source": "foundational layer"
    },
    "tcv_10_year": {
      "value": null,
      "unit": "USD",
      "source": "unavailable"
    }
  },
  "analysis_markdown": "## Growth Analysis\n\nThe full Growth response goes here."
}
```

Recognized Growth keys:

- `number_of_customers`
- `customer_size`
- `term`
- `renewal_rate`
- `tcv_10_year`

## Operation Cost Agent example

```json
{
  "user_editable_parameters": {
    "percentage_of_tcv": {
      "value": 4.5,
      "unit": "percentage",
      "source": "calculated"
    },
    "number_of_cases": {
      "value": 1250,
      "unit": "cases",
      "source": "observed"
    },
    "people_count": {
      "value": 85,
      "unit": "people",
      "source": "observed"
    }
  },
  "analysis_markdown": "## Operation Cost Analysis\n\nThe full Operation Cost response goes here."
}
```

Recognized Operation Cost keys:

- `percentage_of_tcv`
- `number_of_cases`
- `people_count`

## Current behavior

1. The application checks whether the Agent response follows this JSON contract.
2. Recognized values are placed in the corresponding editable fields.
3. Missing, `null`, or unsupported values are shown as blank fields.
4. The `analysis_markdown` content is displayed after the editable fields.
5. Existing plain-Markdown Agent responses continue to work unchanged.

After editing one or more fields, the user can select **Run analysis** in that Agent section. The application sends the original business question and the non-blank edited values to only that Agent. The Agent is instructed to treat them as explicit overrides, recalculate its applicable outputs, and return the same structured response contract. Values in the other Agent section are not changed.
