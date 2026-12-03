import pytest

from ea_multi_agent_streamlit.agent_client import (
    ContainerRestCortexAgentClient,
    build_request_body,
    extract_response_text,
    extract_warnings,
)
from ea_multi_agent_streamlit.config import AgentConfig
from ea_multi_agent_streamlit.runtime import RuntimeContext


def test_request_body_preserves_trimmed_question():
    payload = build_request_body("  What if the term changes?  ")
    assert payload["stream"] is False
    assert payload["messages"][0]["content"][0]["text"] == "What if the term changes?"


def test_blank_question_is_rejected():
    with pytest.raises(ValueError):
        build_request_body("   ")


def test_extracts_top_level_content_text():
    payload = {
        "content": [
            {"type": "text", "text": "First section"},
            {"type": "tool_result", "text": "Do not include"},
            {"type": "text", "text": "Second section"},
        ]
    }
    assert extract_response_text(payload) == "First section\n\nSecond section"


def test_extracts_nested_response_text():
    payload = {"response": {"content": [{"type": "text", "text": "Answer"}]}}
    assert extract_response_text(payload) == "Answer"


def test_extracts_structured_warnings():
    payload = {"warnings": [{"code": 399569, "message": "Tool unavailable"}]}
    assert extract_warnings(payload) == ("399569: Tool unavailable",)


def test_container_client_uses_injected_oauth_token(tmp_path, monkeypatch):
    token_path = tmp_path / "token"
    token_path.write_text("secret-session-token\n", encoding="utf-8")
    runtime = RuntimeContext(
        mode="snowflake_container",
        snowflake_host="https://account.snowflakecomputing.com/",
        token_path=token_path,
    )
    agent = AgentConfig(
        key="growth",
        display_name="Growth Agent",
        qualified_name="DB.SCHEMA.GROWTH_AGENT",
        description="Test",
    )
    captured = {}

    class Response:
        ok = True
        status_code = 200
        text = ""

        @staticmethod
        def json():
            return {"content": [{"type": "text", "text": "Agent answer"}]}

    def fake_post(url, *, headers, json, timeout):
        captured.update(
            {"url": url, "headers": headers, "json": json, "timeout": timeout}
        )
        return Response()

    monkeypatch.setattr("ea_multi_agent_streamlit.agent_client.requests.post", fake_post)
    result = ContainerRestCortexAgentClient(runtime).run(None, agent, "Question")

    assert result.response_text == "Agent answer"
    assert captured["url"].endswith(
        "/api/v2/databases/DB/schemas/SCHEMA/agents/GROWTH_AGENT:run"
    )
    assert captured["headers"]["Authorization"] == "Bearer secret-session-token"
    assert (
        captured["headers"]["X-Snowflake-Authorization-Token-Type"] == "OAUTH"
    )
    assert captured["json"]["messages"][0]["content"][0]["text"] == "Question"
