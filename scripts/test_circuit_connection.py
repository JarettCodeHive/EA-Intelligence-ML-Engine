"""Standalone CIRCUIT connectivity test.

Edit the constants in the CONFIGURATION section and run:

    python scripts/test_circuit_connection.py

This script deliberately does not import project configuration, model code, or
the production CIRCUIT client. It sends one simple scenario to the configured
endpoint and prints the provider response.

Do not commit a real token. Replace it with the placeholder again after local
testing.
"""

from __future__ import annotations

import json
import sys

import requests


# =============================================================================
# CONFIGURATION — replace these values using the CIRCUIT team's documentation.
# =============================================================================

API_URL = "https://replace-with-circuit-endpoint"
API_TOKEN = "replace-with-circuit-token"

# Change these if CIRCUIT uses an API-key header or another authentication
# convention. For example: AUTH_HEADER = "X-API-Key" and AUTH_SCHEME = "".
AUTH_HEADER = "Authorization"
AUTH_SCHEME = "Bearer"

TIMEOUT_SECONDS = 30
VERIFY_SSL = True

# Confirm the correct field name with CIRCUIT. Common alternatives are
# "question", "prompt", "message", or a chat-style "messages" array.
QUERY_FIELD = "query"

SCENARIO = (
    "For an EA What-If scenario, the model calculated that reducing effective "
    "discount by 2 percentage points and increasing renewal rate by 3 percentage "
    "points changes Bookings TCV from $100 million to $108 million. Explain this "
    "result under Growth, Discounting, Customer Value, and Ops Cost & Simplicity. "
    "Use approved Cisco guidance, preserve the supplied numbers, do not invent "
    "missing numerical values, and return supporting references."
)

# Add endpoint-specific fixed fields here after Cisco confirms the request
# contract, for example a knowledge-base or data-source identifier.
EXTRA_REQUEST_FIELDS = {
    # "data_source": "approved-ea-guidance",
}

# Add any other required fixed headers here.
EXTRA_HEADERS = {
    # "X-Cisco-Client-Id": "replace-me",
}


def main() -> int:
    if "replace-with" in API_URL:
        print(
            "Set API_URL at the top of this file before running the test.",
            file=sys.stderr,
        )
        return 2
    if not API_TOKEN or "replace-with" in API_TOKEN:
        print(
            "Set API_TOKEN at the top of this file before running the test.",
            file=sys.stderr,
        )
        return 2

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    headers.update(EXTRA_HEADERS)
    headers[AUTH_HEADER] = "{} {}".format(AUTH_SCHEME, API_TOKEN).strip()

    request_body = {QUERY_FIELD: SCENARIO}
    request_body.update(EXTRA_REQUEST_FIELDS)

    print("Calling CIRCUIT: {}".format(API_URL))
    print("Request body:")
    print(json.dumps(request_body, indent=2))

    try:
        response = requests.post(
            API_URL,
            headers=headers,
            json=request_body,
            timeout=TIMEOUT_SECONDS,
            verify=VERIFY_SSL,
        )
    except requests.RequestException as exc:
        print("CIRCUIT connection failed: {}".format(exc), file=sys.stderr)
        return 1

    print("HTTP status: {}".format(response.status_code))

    try:
        response_body = response.json()
    except ValueError:
        print("Response body (non-JSON):")
        print(response.text)
    else:
        print("Response body:")
        print(json.dumps(response_body, indent=2, sort_keys=True))

    if not response.ok:
        print("CIRCUIT returned an unsuccessful status.", file=sys.stderr)
        return 1

    print("CIRCUIT connection test succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

