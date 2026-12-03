"""Snowflake browser-SSO connection lifecycle for local execution."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import snowflake.connector

from .config import SnowflakeConfig


class SnowflakeConnectionFactory:
    def __init__(self, config: SnowflakeConfig):
        self.config = config

    @contextmanager
    def connect(self) -> Iterator[Any]:
        connection = snowflake.connector.connect(**self.config.connector_kwargs)
        try:
            yield connection
        finally:
            connection.close()
