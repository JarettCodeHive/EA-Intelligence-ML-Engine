import pytest

from ea_generalized_whatif.calculation.safe_evaluator import SafeExpression
from ea_generalized_whatif.errors import CalculationUnavailable, ConfigurationError


def test_registered_style_expression_is_calculated():
    expression = SafeExpression(
        "value_usd / source_duration_months * target_duration_months",
        {"value_usd", "source_duration_months", "target_duration_months"},
    )
    assert expression.evaluate(
        {
            "value_usd": 3000,
            "source_duration_months": 36,
            "target_duration_months": 24,
        }
    ) == pytest.approx(2000)


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('id')",
        "value_usd.__class__",
        "[value_usd][0]",
        "value_usd if value_usd else 0",
    ],
)
def test_prohibited_python_syntax_is_rejected(expression):
    with pytest.raises(ConfigurationError):
        SafeExpression(expression, {"value_usd"})


def test_division_by_zero_is_unavailable():
    expression = SafeExpression("value / divisor", {"value", "divisor"})
    with pytest.raises(CalculationUnavailable):
        expression.evaluate({"value": 1, "divisor": 0})
