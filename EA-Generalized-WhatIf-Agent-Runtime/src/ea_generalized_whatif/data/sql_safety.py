"""Fail closed when a registered query is not a single read-only statement."""

from __future__ import annotations

import re

from ..errors import ConfigurationError


_FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|CREATE|ALTER|DROP|TRUNCATE|COPY|PUT|GET|"
    r"GRANT|REVOKE|CALL|UNDROP|RENAME|REPLACE)\b",
    re.IGNORECASE,
)


def assert_read_only(sql: str) -> None:
    without_comments = re.sub(r"--.*?$|/\*.*?\*/", " ", sql, flags=re.MULTILINE | re.DOTALL)
    stripped = without_comments.strip()
    if not re.match(r"^(SELECT|WITH)\b", stripped, re.IGNORECASE):
        raise ConfigurationError("Registered SQL must begin with SELECT or WITH")
    if _FORBIDDEN.search(stripped):
        raise ConfigurationError("Registered SQL contains a prohibited write operation")
    statements = [part for part in stripped.split(";") if part.strip()]
    if len(statements) != 1:
        raise ConfigurationError("Registered SQL must contain exactly one statement")
