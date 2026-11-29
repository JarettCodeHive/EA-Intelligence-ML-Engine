"""Tamper-evident numerical result passed to the explanation stage."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping


def _canonical(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


@dataclass(frozen=True)
class LockedResult:
    payload: dict[str, Any]
    sha256: str

    @classmethod
    def create(cls, payload: Mapping[str, Any]) -> "LockedResult":
        copied = json.loads(json.dumps(payload, default=str))
        digest = hashlib.sha256(_canonical(copied).encode("utf-8")).hexdigest()
        return cls(payload=copied, sha256=digest)

    def verify(self) -> bool:
        current = hashlib.sha256(_canonical(self.payload).encode("utf-8")).hexdigest()
        return current == self.sha256

    def as_dict(self) -> dict[str, Any]:
        return {"payload": self.payload, "sha256": self.sha256}
