from pathlib import Path

import pytest

from ea_generalized_whatif.data.sql_safety import assert_read_only
from ea_generalized_whatif.errors import ConfigurationError


ROOT = Path(__file__).resolve().parents[1]


def test_all_registered_sql_templates_are_read_only():
    for path in (ROOT / "sql").glob("*.sql"):
        assert_read_only(path.read_text())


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
