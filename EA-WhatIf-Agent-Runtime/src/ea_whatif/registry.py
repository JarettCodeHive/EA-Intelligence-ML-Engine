"""Scenario registry: add capabilities without changing agent connectivity."""

from __future__ import annotations

from typing import Any

from .scenarios.base import Scenario
from .scenarios.term_growth import TermGrowthScenario


class ScenarioRegistry:
    def __init__(self, settings: Any | None = None) -> None:
        scenarios = [TermGrowthScenario(settings)]
        self._scenarios: dict[str, Scenario] = {item.key: item for item in scenarios}

    def get(self, key: str) -> Scenario:
        try:
            return self._scenarios[key]
        except KeyError as exc:
            supported = ", ".join(sorted(self._scenarios))
            raise KeyError(f"Unsupported scenario {key!r}; supported: {supported}") from exc

    def keys(self) -> list[str]:
        return sorted(self._scenarios)
