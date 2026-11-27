"""Small Snowflake access layer used by governed scenario handlers."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Sequence

from .config import Settings


class SnowflakeSession:
    """Query facade bound to one authenticated Snowflake connection."""

    def __init__(self, connection: Any):
        self.connection = connection

    def query(
        self, sql: str, parameters: Sequence[Any] | None = None
    ) -> list[dict[str, Any]]:
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql, parameters or ())
            columns = [item[0].lower() for item in cursor.description or ()]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()


class SnowflakeClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    @contextmanager
    def connect(self) -> Iterator[Any]:
        # Keep the optional dependency out of offline unit tests.
        import snowflake.connector

        connection = snowflake.connector.connect(**self.settings.connector_kwargs)
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def session(self) -> Iterator[SnowflakeSession]:
        """Reuse one SSO login and connection for a complete scenario run."""
        with self.connect() as connection:
            yield SnowflakeSession(connection)

    def query(
        self, sql: str, parameters: Sequence[Any] | None = None
    ) -> list[dict[str, Any]]:
        with self.session() as session:
            return session.query(sql, parameters)

    def connection_context(self) -> dict[str, Any]:
        rows = self.query(
            "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), "
            "CURRENT_DATABASE(), CURRENT_SCHEMA()"
        )
        return rows[0] if rows else {}

