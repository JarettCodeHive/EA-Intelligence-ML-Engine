"""Protocol shared by scenario implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Mapping


class Scenario(ABC):
    key: str
    description: str

    @abstractmethod
    def execute(
        self,
        query_client: Any,
        filters: Mapping[str, Any],
        assumptions: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Return a small, serializable result contract."""

    @abstractmethod
    def explanation_prompt(self, result: Mapping[str, Any]) -> str:
        """Build grounded agent context from a calculated result."""

