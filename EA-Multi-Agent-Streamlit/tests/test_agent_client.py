import pytest

from ea_multi_agent_streamlit.agent_client import (
    build_request_body,
    extract_response_text,
    extract_warnings,
)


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
