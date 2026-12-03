"""Call deployed Snowflake Cortex Agent objects through DATA_AGENT_RUN."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import requests

from .config import (
    AGENT_REQUEST_TIMEOUT_SECONDS,
    AgentConfig,
    validate_qualified_name,
)
from .errors import AgentCallError
from .models import AgentResult
from .runtime import RuntimeContext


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


class LocalSqlCortexAgentClient:
    """Use the authenticated local connector session and DATA_AGENT_RUN."""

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


def _normalize_host(host: str) -> str:
    return host.removeprefix("https://").removeprefix("http://").rstrip("/")


def _read_session_token(token_path: Path) -> str:
    try:
        token = token_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise AgentCallError(
            f"Unable to read the Snowflake container session token: {exc}"
        ) from exc
    if not token:
        raise AgentCallError("Snowflake container session token is empty")
    return token


class ContainerRestCortexAgentClient:
    """Call Cortex Agents with Snowflake's injected container OAuth token."""

    def __init__(
        self,
        runtime: RuntimeContext,
        *,
        timeout_seconds: int = AGENT_REQUEST_TIMEOUT_SECONDS,
    ):
        if not runtime.is_container or not runtime.snowflake_host or not runtime.token_path:
            raise ValueError("Container Agent client requires a Snowflake container runtime")
        self.host = _normalize_host(runtime.snowflake_host)
        self.token_path = runtime.token_path
        self.timeout_seconds = timeout_seconds

    def run(self, connection: Any, agent: AgentConfig, question: str) -> AgentResult:
        del connection  # Container authentication does not use a connector session.
        validate_qualified_name(agent.qualified_name)
        database, schema, name = agent.qualified_name.split(".")
        endpoint = (
            f"https://{self.host}/api/v2/databases/{database}"
            f"/schemas/{schema}/agents/{name}:run"
        )
        token = _read_session_token(self.token_path)
        started = time.perf_counter()
        try:
            response = requests.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Snowflake-Authorization-Token-Type": "OAUTH",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=build_request_body(question),
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            raise AgentCallError(
                f"{agent.display_name} request failed: {exc}"
            ) from exc
        elapsed = time.perf_counter() - started

        if not response.ok:
            body = response.text[:2_000]
            raise AgentCallError(
                f"{agent.display_name} returned HTTP {response.status_code}: {body}"
            )
        try:
            payload = response.json()
        except requests.JSONDecodeError as exc:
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


# Backward-compatible name for code that imported the original local client.
CortexAgentClient = LocalSqlCortexAgentClient
