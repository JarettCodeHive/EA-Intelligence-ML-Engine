"""Coordinate the two Agent calls over one local SSO connection."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Iterable

from .agent_client import CortexAgentClient
from .config import AgentConfig, SnowflakeConfig
from .models import AgentResult, CombinedReport
from .snowflake_client import SnowflakeConnectionFactory


class MultiAgentAnalysisService:
    def __init__(
        self,
        snowflake: SnowflakeConfig,
        agents: Iterable[AgentConfig],
        client: CortexAgentClient | None = None,
    ):
        self.connection_factory = SnowflakeConnectionFactory(snowflake)
        self.agents = tuple(agents)
        self.client = client or CortexAgentClient()

    def run(self, question: str) -> CombinedReport:
        if not question.strip():
            raise ValueError("Question cannot be blank")

        results: list[AgentResult] = []
        with self.connection_factory.connect() as connection:
            for agent in self.agents:
                started = time.perf_counter()
                try:
                    result = self.client.run(connection, agent, question)
                except Exception as exc:  # preserve the other Agent's result
                    result = AgentResult(
                        key=agent.key,
                        display_name=agent.display_name,
                        qualified_name=agent.qualified_name,
                        status="error",
                        response_text=None,
                        elapsed_seconds=time.perf_counter() - started,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                results.append(result)

        return CombinedReport(
            question=question.strip(),
            generated_at=datetime.now(timezone.utc),
            results=tuple(results),
        )
