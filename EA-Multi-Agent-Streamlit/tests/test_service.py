from datetime import datetime

from ea_multi_agent_streamlit.config import AGENTS, SNOWFLAKE
from ea_multi_agent_streamlit.models import AgentResult
from ea_multi_agent_streamlit.runtime import RuntimeContext
from ea_multi_agent_streamlit.service import MultiAgentAnalysisService


def test_container_mode_does_not_open_local_sso(tmp_path, monkeypatch):
    token_path = tmp_path / "token"
    token_path.write_text("token", encoding="utf-8")
    runtime = RuntimeContext(
        mode="snowflake_container",
        snowflake_host="account.snowflakecomputing.com",
        token_path=token_path,
    )

    class FakeContainerClient:
        def __init__(self, received_runtime):
            assert received_runtime == runtime

        def run(self, connection, agent, question):
            assert connection is None
            return AgentResult(
                key=agent.key,
                display_name=agent.display_name,
                qualified_name=agent.qualified_name,
                status="complete",
                response_text=f"{agent.key}: {question}",
                elapsed_seconds=0.01,
            )

    def fail_if_local_connection_is_opened(*args, **kwargs):
        raise AssertionError("Container mode must not open an externalbrowser connection")

    monkeypatch.setattr(
        "ea_multi_agent_streamlit.service.ContainerRestCortexAgentClient",
        FakeContainerClient,
    )
    monkeypatch.setattr(
        "ea_multi_agent_streamlit.service.SnowflakeConnectionFactory.connect",
        fail_if_local_connection_is_opened,
    )

    report = MultiAgentAnalysisService(SNOWFLAKE, AGENTS, runtime=runtime).run(
        "Test question"
    )
    assert len(report.results) == 2
    assert all(result.succeeded for result in report.results)
    assert isinstance(report.generated_at, datetime)


def test_single_agent_reanalysis_uses_only_selected_agent(tmp_path, monkeypatch):
    token_path = tmp_path / "token"
    token_path.write_text("token", encoding="utf-8")
    runtime = RuntimeContext(
        mode="snowflake_container",
        snowflake_host="account.snowflakecomputing.com",
        token_path=token_path,
    )
    calls = []

    class FakeContainerClient:
        def __init__(self, received_runtime):
            assert received_runtime == runtime

        def run(self, connection, agent, question):
            calls.append((agent.key, question))
            return AgentResult(
                key=agent.key,
                display_name=agent.display_name,
                qualified_name=agent.qualified_name,
                status="complete",
                response_text="Updated analysis",
                elapsed_seconds=0.01,
            )

    monkeypatch.setattr(
        "ea_multi_agent_streamlit.service.ContainerRestCortexAgentClient",
        FakeContainerClient,
    )

    selected = AGENTS[0]
    result = MultiAgentAnalysisService(
        SNOWFLAKE, AGENTS, runtime=runtime
    ).run_agent(selected, "Recalculate Growth")

    assert result.key == "growth"
    assert calls == [("growth", "Recalculate Growth")]
