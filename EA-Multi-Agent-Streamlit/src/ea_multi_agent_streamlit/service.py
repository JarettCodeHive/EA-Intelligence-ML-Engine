"""Coordinate the two Agent calls over one local SSO connection."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Iterable

from .agent_client import ContainerRestCortexAgentClient, LocalSqlCortexAgentClient
from .config import AgentConfig, SnowflakeConfig
from .models import AgentResult, CombinedReport
from .snowflake_client import SnowflakeConnectionFactory
from .runtime import RuntimeContext, detect_runtime


class MultiAgentAnalysisService:
    def __init__(
        self,
        snowflake: SnowflakeConfig,
        agents: Iterable[AgentConfig],
        runtime: RuntimeContext | None = None,
    ):
        self.connection_factory = SnowflakeConnectionFactory(snowflake)
        self.agents = tuple(agents)
        self.runtime = runtime or detect_runtime()

    def run(self, question: str) -> CombinedReport:
        if not question.strip():
            raise ValueError("Question cannot be blank")

        results: list[AgentResult] = []
        if self.runtime.is_container:
            client = ContainerRestCortexAgentClient(self.runtime)
            for agent in self.agents:
                results.append(self._run_one(client, None, agent, question))
        else:
            client = LocalSqlCortexAgentClient()
            with self.connection_factory.connect() as connection:
                for agent in self.agents:
                    results.append(self._run_one(client, connection, agent, question))

        return CombinedReport(
            question=question.strip(),
            generated_at=datetime.now(timezone.utc),
            results=tuple(results),
        )

    def run_agent(self, agent: AgentConfig, question: str) -> AgentResult:
        """Run one configured Agent, used for section-level recalculation."""

        if not question.strip():
            raise ValueError("Question cannot be blank")

        if self.runtime.is_container:
            client = ContainerRestCortexAgentClient(self.runtime)
            return self._run_one(client, None, agent, question)

        client = LocalSqlCortexAgentClient()
        with self.connection_factory.connect() as connection:
            return self._run_one(client, connection, agent, question)

    @staticmethod
    def _run_one(
        client: object,
        connection: object,
        agent: AgentConfig,
        question: str,
    ) -> AgentResult:
        started = time.perf_counter()
        try:
            return client.run(connection, agent, question)  # type: ignore[attr-defined]
        except Exception as exc:  # preserve the other Agent's result
            return AgentResult(
                key=agent.key,
                display_name=agent.display_name,
                qualified_name=agent.qualified_name,
                status="error",
                response_text=None,
                elapsed_seconds=time.perf_counter() - started,
                error=f"{type(exc).__name__}: {exc}",
            )
