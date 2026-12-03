from ea_multi_agent_streamlit.config import AGENTS, validate_qualified_name
from ea_multi_agent_streamlit.errors import ConfigurationError


def test_two_distinct_agents_are_configured():
    assert [agent.key for agent in AGENTS] == ["growth", "ops_cost"]
    assert len({agent.qualified_name for agent in AGENTS}) == 2


def test_qualified_name_validation():
    assert validate_qualified_name("DB.SCHEMA.AGENT") == "DB.SCHEMA.AGENT"


def test_qualified_name_rejects_sql_content():
    try:
        validate_qualified_name("DB.SCHEMA.AGENT;DROP_TABLE")
    except ConfigurationError:
        pass
    else:
        raise AssertionError("Unsafe identifier should have been rejected")
