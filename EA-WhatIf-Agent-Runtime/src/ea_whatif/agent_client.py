"""Clients for invoking a configured Snowflake Cortex Agent."""

from __future__ import annotations

import json
from typing import Any

import requests

from .config import Settings, validate_identifier


def request_body(question: str) -> dict[str, Any]:
    return {
        "messages": [
            {
                "role": "user",
                "content": [{"type": "text", "text": question}],
            }
        ],
        "stream": False,
    }


def extract_text(payload: dict[str, Any]) -> str:
    texts = [
        item.get("text", "")
        for item in payload.get("content", [])
        if item.get("type") == "text"
    ]
    return "\n".join(text for text in texts if text).strip()


class CortexAgentClient:
    """Invoke an agent through DATA_AGENT_RUN on an existing connection."""

    def __init__(self, settings: Settings):
        self.settings = settings
        validate_identifier(settings.agent_name, qualified=True)

    def run_sql(self, connection: Any, question: str) -> dict[str, Any]:
        body = json.dumps(request_body(question), separators=(",", ":"))
        # Agent name is configuration-controlled and validated; request content is bound.
        sql = (
            "SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN("
            f"'{self.settings.agent_name}', %s) AS RESPONSE"
        )
        cursor = connection.cursor()
        try:
            cursor.execute(sql, (body,))
            raw = cursor.fetchone()[0]
        finally:
            cursor.close()
        return json.loads(raw) if isinstance(raw, str) else raw

    def run_rest(self, connection: Any, question: str) -> dict[str, Any]:
        """Compatibility path based on the connector session-token example."""
        database, schema, agent = self.settings.agent_name.split(".")
        endpoint = f"/api/v2/databases/{database}/schemas/{schema}/agents/{agent}:run"
        token = connection.rest.token
        response = requests.post(
            self.settings.account_url + endpoint,
            headers={
                "Authorization": f'Snowflake Token="{token}"',
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=request_body(question),
            timeout=900,
        )
        if not response.ok:
            raise RuntimeError(f"{response.status_code}: {response.text}")
        return response.json()

