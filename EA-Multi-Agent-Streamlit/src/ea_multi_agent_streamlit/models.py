"""Data contracts used between the Agent client, UI, and report exporters."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class AgentResult:
    key: str
    display_name: str
    qualified_name: str
    status: str
    response_text: str | None
    elapsed_seconds: float
    warnings: tuple[str, ...] = field(default_factory=tuple)
    error: str | None = None
    raw_response: dict[str, Any] | None = None

    @property
    def succeeded(self) -> bool:
        return self.status == "complete" and bool(self.response_text)


@dataclass(frozen=True)
class CombinedReport:
    question: str
    generated_at: datetime
    results: tuple[AgentResult, ...]

    @property
    def has_content(self) -> bool:
        return any(result.response_text or result.error for result in self.results)
