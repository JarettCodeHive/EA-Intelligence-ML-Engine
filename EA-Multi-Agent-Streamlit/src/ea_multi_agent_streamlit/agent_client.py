"""Call deployed Snowflake Cortex Agent objects through DATA_AGENT_RUN."""

from __future__ import annotations

import json
import time
from typing import Any

from .config import AgentConfig, validate_qualified_name
from .errors import AgentCallError
from .models import AgentResult


def build_request_body(question: str) -> dict[str, Any]:
    if not question.strip():
        raise ValueError("Question cannot be blank")
    return {
        "messages": [
            {
                "role": "user",
                "content": [{"type": "text", "text": question.strip()}],
            }
        ],
        "stream": False,
    }


def _content_text(content: Any) -> list[str]:
    if not isinstance(content, list):
        return []
    values: list[str] = []
    for item in content:
        if isinstance(item, str) and item.strip():
            values.append(item.strip())
        elif isinstance(item, dict):
            text = item.get("text")
            if item.get("type") == "text" and isinstance(text, str) and text.strip():
                values.append(text.strip())
    return values


def extract_response_text(payload: dict[str, Any]) -> str:
    """Extract text from the known non-streaming Cortex Agent response shapes."""

    candidates: list[str] = []
    candidates.extend(_content_text(payload.get("content")))

    for key in ("response", "message", "result"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            candidates.extend(_content_text(nested.get("content")))
            for text_key in ("text", "answer", "response"):
                value = nested.get(text_key)
                if isinstance(value, str) and value.strip():
                    candidates.append(value.strip())

    for key in ("text", "answer"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            candidates.append(value.strip())

    return "\n\n".join(dict.fromkeys(candidates)).strip()


def extract_warnings(payload: dict[str, Any]) -> tuple[str, ...]:
    warnings = payload.get("warnings")
    if not isinstance(warnings, list):
        return ()
    values: list[str] = []
    for warning in warnings:
        if isinstance(warning, str):
            values.append(warning)
        elif isinstance(warning, dict):
            code = warning.get("code")
            message = warning.get("message") or warning.get("text")
            label = ": ".join(str(value) for value in (code, message) if value)
            values.append(label or json.dumps(warning, default=str))
    return tuple(values)


class CortexAgentClient:
    def run(self, connection: Any, agent: AgentConfig, question: str) -> AgentResult:
        validate_qualified_name(agent.qualified_name)
        request_json = json.dumps(
            build_request_body(question), separators=(",", ":"), ensure_ascii=False
        )
        sql = (
            "SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN("
            f"'{agent.qualified_name}', %s) AS RESPONSE"
        )
        started = time.perf_counter()
        cursor = connection.cursor()
        try:
            cursor.execute(sql, (request_json,))
            row = cursor.fetchone()
        finally:
            cursor.close()

        elapsed = time.perf_counter() - started
        if not row:
            raise AgentCallError(f"{agent.display_name} returned no database row")

        raw = row[0]
        try:
            payload = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as exc:
            raise AgentCallError(
                f"{agent.display_name} returned invalid JSON: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise AgentCallError(
                f"{agent.display_name} returned {type(payload).__name__}, expected an object"
            )

        text = extract_response_text(payload)
        if not text:
            raise AgentCallError(f"{agent.display_name} response contained no text")

        return AgentResult(
            key=agent.key,
            display_name=agent.display_name,
            qualified_name=agent.qualified_name,
            status="complete",
            response_text=text,
            elapsed_seconds=elapsed,
            warnings=extract_warnings(payload),
            raw_response=payload,
        )
