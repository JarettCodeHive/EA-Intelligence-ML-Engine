"""Snowflake Cortex Agent clients using an existing authenticated connection."""

from __future__ import annotations

import json
from typing import Any

import requests

from .config import RuntimeSettings, validate_identifier
from .errors import PlanningError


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
    text_items = [
        item.get("text", "")
        for item in payload.get("content", [])
        if item.get("type") == "text"
    ]
    return "\n".join(value for value in text_items if value).strip()


class CortexAgentClient:
    def __init__(self, settings: RuntimeSettings):
        self.settings = settings
        validate_identifier(settings.agent_name, qualified=True)

    def run_sql(self, connection: Any, prompt: str) -> dict[str, Any]:
        body = json.dumps(request_body(prompt), separators=(",", ":"))
        sql = (
            "SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN("
            f"'{self.settings.agent_name}', %s) AS RESPONSE"
        )
        cursor = connection.cursor()
        try:
            cursor.execute(sql, (body,))
            row = cursor.fetchone()
        finally:
            cursor.close()
        if not row:
            raise PlanningError("Cortex Agent returned no response")
        raw = row[0]
        return json.loads(raw) if isinstance(raw, str) else raw

    def run_rest(self, connection: Any, prompt: str) -> dict[str, Any]:
        database, schema, agent = self.settings.agent_name.split(".")
        endpoint = f"/api/v2/databases/{database}/schemas/{schema}/agents/{agent}:run"
        response = requests.post(
            self.settings.account_url + endpoint,
            headers={
                "Authorization": f'Snowflake Token="{connection.rest.token}"',
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=request_body(prompt),
            timeout=900,
        )
        if not response.ok:
            raise PlanningError(f"Cortex Agent HTTP {response.status_code}: {response.text}")
        return response.json()
