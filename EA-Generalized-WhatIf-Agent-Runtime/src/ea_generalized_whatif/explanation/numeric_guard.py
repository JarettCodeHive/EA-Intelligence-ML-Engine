"""Detect numbers in Agent prose that are absent from the locked result."""

from __future__ import annotations

import math
import re
from typing import Any

from ..calculation import LockedResult
from ..errors import ExplanationError


_NUMBER = re.compile(r"(?<![A-Za-z])[-+]?\$?\d[\d,]*(?:\.\d+)?%?")


def _numbers(value: Any) -> list[float]:
    found: list[float] = []
    if isinstance(value, bool) or value is None:
        return found
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isfinite(number):
            found.append(number)
        return found
    if isinstance(value, str):
        for match in _NUMBER.findall(value):
            cleaned = match.replace("$", "").replace(",", "").replace("%", "")
            try:
                found.append(float(cleaned))
            except ValueError:
                pass
        return found
    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(_numbers(key))
            found.extend(_numbers(item))
        return found
    if isinstance(value, (list, tuple)):
        for item in value:
            found.extend(_numbers(item))
    return found


class NumericDriftGuard:
    def validate(self, explanation: str, locked: LockedResult) -> None:
        if not locked.verify():
            raise ExplanationError("Locked numerical result failed integrity verification")
        allowed = _numbers(locked.payload)
        unexpected: list[float] = []
        prose_without_list_markers = re.sub(
            r"(?m)^\s*(?:#+\s*)?\d+[.):\-]\s*", "", explanation
        )
        for value in _numbers(prose_without_list_markers):
            if not any(self._close(value, candidate) for candidate in allowed):
                unexpected.append(value)
        if unexpected:
            unique = sorted(set(unexpected))
            raise ExplanationError(
                "Agent explanation introduced numbers absent from the locked result: "
                + ", ".join(f"{value:g}" for value in unique)
            )

    @staticmethod
    def _close(actual: float, allowed: float) -> bool:
        tolerance = max(0.02, abs(allowed) * 0.0005)
        if abs(actual - allowed) <= tolerance:
            return True
        # Permit conventional display rounding to 0, 1, or 2 decimal places.
        return any(actual == round(allowed, places) for places in (0, 1, 2))
