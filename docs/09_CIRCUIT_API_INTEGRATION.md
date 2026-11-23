# CIRCUIT API Integration

## Purpose

This integration asks Cisco CIRCUIT to produce a grounded business explanation
after the EA What-If model and scenario engine have completed their numerical
calculation.

The implementation assumes the selected CIRCUIT endpoint performs both
retrieval and answer generation. No additional LLM is invoked by this
application.

If the selected endpoint returns only document passages, a separate generation
step will be required and this assumption must be revisited.

## Runtime flow

```text
ScenarioEngine.run_scenario()
        |
        | locked aggregate metrics, attribution, diagnostics and warnings
        v
app.py builds a standardized scenario payload
        |
        v
CircuitClient sends one HTTP POST request
        |
        v
CIRCUIT retrieves approved guidance and generates an explanation
        |
        v
CircuitClient normalizes the answer, lenses and references
        |
        v
Streamlit displays model values and CIRCUIT explanations together
```

The CIRCUIT call is deliberately outside `scenario_engine.py`. Numerical model
execution must continue to work when CIRCUIT is unavailable.

## Code changes

### `circuit_client.py`

This module owns the API boundary:

- Builds a small aggregate scenario payload.
- Creates a stable payload fingerprint.
- Applies authentication and request headers.
- Calls the configured endpoint with a timeout and TLS verification.
- Normalizes structured lens responses or common generated-answer envelopes.
- Raises explicit configuration, transport and response errors.

The final CIRCUIT API schema is not yet available. Once Cisco supplies it, the
contract-specific changes should be limited to:

- `CircuitClient.prepare_request()` for the outgoing request body.
- `normalize_response()` for the incoming response body.

### `config.py`

Adds environment-driven CIRCUIT settings. No credential is stored in source.

### `app.py`

The integration point is immediately downstream of:

```python
result = engine.run_scenario(qid, lever_values)
```

The application:

1. Builds the CIRCUIT payload from the completed result.
2. Waits for the user to click **Generate CIRCUIT explanation**.
3. Calls CIRCUIT once rather than on every Streamlit slider rerun.
4. Stores the answer in `st.session_state`.
5. Invalidates the answer when the quarter, prompt, levers or results change.
6. Shows errors without hiding or changing numerical results.
7. Renders an Overview, four business lenses and Sources.

The explanation is shown after result attribution and before baseline detail.

### `scripts/test_circuit_connection.py`

This is an intentionally standalone connectivity probe. It does not import
`config.py`, the model, the application payload builder, or `CircuitClient`.
Its endpoint, token, authentication convention, request field and one sample
scenario are constants at the top of the file. This makes it possible to test
the CIRCUIT contract before connecting it to the application.

Do not commit a real token. Restore the placeholder after local testing.

## Configuration

Set the following environment variables. Exact values and authentication
requirements must be confirmed with the CIRCUIT team.

| Variable | Required | Purpose |
| --- | --- | --- |
| `CIRCUIT_API_URL` | Yes | Complete explanation endpoint URL |
| `CIRCUIT_API_TOKEN` | Depends | Bearer or scheme-based token |
| `CIRCUIT_API_KEY` | Depends | API key when required |
| `CIRCUIT_AUTH_HEADER` | No | Defaults to `Authorization` |
| `CIRCUIT_AUTH_SCHEME` | No | Defaults to `Bearer` |
| `CIRCUIT_API_KEY_HEADER` | No | Defaults to `X-API-Key` |
| `CIRCUIT_TIMEOUT_SECONDS` | No | Defaults to 30 seconds |
| `CIRCUIT_VERIFY_SSL` | No | Defaults to `true`; do not disable in production |
| `CIRCUIT_DATA_SOURCE` | Depends | Approved EA guidance collection/index |
| `CIRCUIT_METADATA_FILTER_JSON` | No | JSON metadata filters for retrieval |
| `CIRCUIT_EXTRA_HEADERS_JSON` | No | Additional approved headers as JSON |

Example for WSL/bash:

```bash
export CIRCUIT_API_URL="https://circuit.example/api/explain"
export CIRCUIT_API_TOKEN="replace-with-approved-token"
export CIRCUIT_DATA_SOURCE="approved-ea-guidance"
export CIRCUIT_METADATA_FILTER_JSON='{"approval_status":"approved"}'
```

The `.env.example` file lists the same settings. A shell does not automatically
load `.env`; export the variables through the approved local or deployment
secret mechanism before starting Streamlit.

## Request data

Only aggregate scenario information is sent:

- Original scenario question.
- Fiscal quarter.
- Active lever values.
- Baseline and scenario metrics.
- Absolute and percentage impacts.
- Per-lever attribution and calculation provenance.
- Model diagnostics and status.
- Warnings.
- Instructions to preserve numbers and avoid unsupported claims.

The request excludes feature tables, customer rows, Snowflake extracts, model
artifacts and credentials.

The provisional HTTP body uses:

```json
{
  "query": "Explain the supplied EA What-If numerical result...",
  "scenario_context": {
    "task": "explain_ea_what_if_scenario",
    "scenario": {},
    "metrics": [],
    "attribution": [],
    "required_lenses": []
  },
  "requested_response": {
    "format": "json",
    "fields": [
      "summary",
      "lenses",
      "assumptions",
      "limitations",
      "references"
    ]
  }
}
```

This is an application-side contract proposal, not a confirmed CIRCUIT schema.

## Preferred response

```json
{
  "summary": "Overall grounded explanation...",
  "lenses": {
    "growth": {
      "status": "available",
      "explanation": "...",
      "references": ["ref-1"]
    },
    "discounting": {
      "status": "available",
      "explanation": "...",
      "references": ["ref-2"]
    },
    "customer_value": {
      "status": "available",
      "explanation": "...",
      "references": ["ref-3"]
    },
    "ops_cost_and_simplicity": {
      "status": "not_available",
      "explanation": "The current data does not quantify this lens.",
      "references": ["ref-4"]
    }
  },
  "assumptions": ["..."],
  "limitations": ["..."],
  "references": [
    {
      "id": "ref-1",
      "title": "EA Guidance",
      "document_id": "EA-001",
      "version": "2.0",
      "page": 10,
      "url": "https://..."
    }
  ]
}
```

The client also recognizes common text fields such as `answer`, `content`,
`text` and `message`. A plain generated answer appears in Overview; separate
lens tabs require a structured `lenses` object.

## UI behavior

The **Business lens explanation** section contains:

- **Overview:** CIRCUIT summary, assumptions and limitations.
- **Growth:** locked Bookings TCV values plus CIRCUIT context.
- **Discounting:** locked effective-discount values plus CIRCUIT context.
- **Customer Value:** locked Customer Value and customer-count values plus context.
- **Ops Cost & Simplicity:** `Not available` numerically, plus qualitative context.
- **Sources:** returned document metadata and CIRCUIT request ID.

The local numerical dashboard remains available when CIRCUIT is not configured,
times out or returns an error.

## Connection test

Edit the `API_URL`, `API_TOKEN`, `AUTH_HEADER`, `AUTH_SCHEME`, `QUERY_FIELD`,
`EXTRA_REQUEST_FIELDS` and `EXTRA_HEADERS` constants as required by the CIRCUIT
documentation, then run:

```bash
python scripts/test_circuit_connection.py
```

The script prints the request body, HTTP status, and complete JSON or text
response. It sends only the single `SCENARIO` string and any explicitly added
fixed request fields; it does not build the application's aggregate payload.

Exit codes:

- `0`: successful API response.
- `1`: CIRCUIT request/response failure.
- `2`: endpoint or token placeholder has not been replaced.

## Controls and limitations

1. CIRCUIT never changes model values.
2. No customer-level records are sent.
3. CIRCUIT failure does not fail scenario execution.
4. A user action triggers the API call; slider reruns do not.
5. Explanations are invalidated when scenario inputs change.
6. Ops Cost remains numerically unavailable until supported data or an approved calculation exists.
7. TLS verification is enabled by default.
8. Credentials must use an approved secret-management mechanism.
9. The exact request and authentication contract still requires Cisco confirmation.
10. Production use requires Cisco review of access control, logging, retention, rate limits and data classification.

