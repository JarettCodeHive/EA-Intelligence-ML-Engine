from pathlib import Path

import pytest

from ea_generalized_whatif.data.sql_safety import assert_read_only
from ea_generalized_whatif.errors import ConfigurationError


ROOT = Path(__file__).resolve().parents[1]


def test_all_registered_sql_templates_are_read_only():
    for path in (ROOT / "sql").glob("*.sql"):
        assert_read_only(path.read_text())


def test_try_to_double_converts_source_values_through_varchar():
    """Snowflake rejects TRY_CAST from NUMBER directly to FLOAT."""
    for path in (ROOT / "sql").glob("*.sql"):
        sql = path.read_text()
        for line in sql.splitlines():
            if "TRY_TO_DOUBLE(" in line:
                assert "::VARCHAR)" in line


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM important_table",
        "WITH x AS (SELECT 1) UPDATE important_table SET value = 2",
        "SELECT 1; DROP TABLE important_table",
        "CALL dangerous_procedure()",
    ],
)
def test_write_or_multi_statement_sql_is_rejected(sql):
    with pytest.raises(ConfigurationError):
        assert_read_only(sql)
