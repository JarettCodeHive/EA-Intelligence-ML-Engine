from ea_multi_agent_streamlit.response_contract import (
    build_reanalysis_prompt,
    parse_agent_response,
)


def test_plain_markdown_is_preserved_and_parameters_are_blank():
    parsed = parse_agent_response("growth", "## Existing Growth response")

    assert parsed.analysis_markdown == "## Existing Growth response"
    assert parsed.parameter_values["number_of_customers"] == ""
    assert parsed.parameter_values["tcv_10_year"] == ""
    assert parsed.is_structured is False


def test_growth_structured_response_prefills_known_values():
    response = """{
      "user_editable_parameters": {
        "number_of_customers": {"value": 7938, "unit": "customers"},
        "customer_size": {"value": 227737.01},
        "term": {"value": 3},
        "renewal_rate": {"value": null}
      },
      "analysis_markdown": "## Growth Analysis"
    }"""

    parsed = parse_agent_response("growth", response)

    assert parsed.analysis_markdown == "## Growth Analysis"
    assert parsed.parameter_values["number_of_customers"] == "7938"
    assert parsed.parameter_values["customer_size"] == "227737.01"
    assert parsed.parameter_values["renewal_rate"] == ""
    assert parsed.parameter_values["tcv_10_year"] == ""
    assert parsed.is_structured is True


def test_ops_cost_fenced_json_is_supported():
    response = """```json
    {
      "user_editable_parameters": {
        "percentage_of_tcv": {"value": 4.5},
        "number_of_cases": {"value": 1250},
        "people_count": {"value": 85}
      },
      "analysis_markdown": "## Operation Cost Analysis"
    }
    ```"""

    parsed = parse_agent_response("ops_cost", response)

    assert parsed.parameter_values == {
        "percentage_of_tcv": "4.5",
        "number_of_cases": "1250",
        "people_count": "85",
    }
    assert parsed.analysis_markdown == "## Operation Cost Analysis"


def test_reanalysis_prompt_includes_only_non_blank_overrides():
    prompt = build_reanalysis_prompt(
        "What if the term changes?",
        "growth",
        {
            "number_of_customers": "8,500",
            "customer_size": "",
            "term": "1",
        },
    )

    assert "Original business question:\nWhat if the term changes?" in prompt
    assert "Number of customers: 8,500 (customers)" in prompt
    assert "Term: 1 (years or months)" in prompt
    assert "Customer size:" not in prompt
    assert "Do not invent values for blank parameters" in prompt
