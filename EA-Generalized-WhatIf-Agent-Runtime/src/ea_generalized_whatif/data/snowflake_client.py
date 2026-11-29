"""Snowflake connection and parameterized query execution."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Sequence

from ..config import RuntimeSettings
from .sql_safety import assert_read_only


class SnowflakeSession:
    def __init__(self, connection: Any):
        self.connection = connection

    def query(
        self, sql: str, parameters: Sequence[Any] | None = None
    ) -> list[dict[str, Any]]:
        assert_read_only(sql)
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql, parameters or ())
            columns = [column[0].lower() for column in cursor.description or ()]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()


class SnowflakeClient:
    def __init__(self, settings: RuntimeSettings):
        self.settings = settings

    @contextmanager
    def connect(self) -> Iterator[Any]:
        import snowflake.connector

        connection = snowflake.connector.connect(**self.settings.connector_kwargs)
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def session(self) -> Iterator[SnowflakeSession]:
        with self.connect() as connection:
            yield SnowflakeSession(connection)

    def connection_context(self) -> dict[str, Any]:
        with self.session() as session:
            rows = session.query(
                "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), "
                "CURRENT_DATABASE(), CURRENT_SCHEMA()"
            )
        return rows[0] if rows else {}
