"""Detect whether the app is local or inside Snowflake container runtime."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


SNOWFLAKE_SESSION_TOKEN_PATH = Path("/snowflake/session/token")


@dataclass(frozen=True)
class RuntimeContext:
    mode: str
    snowflake_host: str | None
    token_path: Path | None

    @property
    def is_container(self) -> bool:
        return self.mode == "snowflake_container"

    @property
    def display_name(self) -> str:
        return (
            "Snowflake container runtime"
            if self.is_container
            else "Local browser SSO"
        )


def detect_runtime(
    *,
    token_path: Path = SNOWFLAKE_SESSION_TOKEN_PATH,
    environment: Mapping[str, str] | None = None,
) -> RuntimeContext:
    """Select container mode only when both Snowflake signals are available."""

    environment = os.environ if environment is None else environment
    host = environment.get("SNOWFLAKE_HOST", "").strip()
    if token_path.is_file() and host:
        return RuntimeContext(
            mode="snowflake_container",
            snowflake_host=host,
            token_path=token_path,
        )
    return RuntimeContext(mode="local_sso", snowflake_host=None, token_path=None)
