import copy

import pytest

from ea_generalized_whatif.calculation import MonteCarloEngine
from ea_generalized_whatif.errors import CalculationUnavailable


def test_monte_carlo_is_reproducible_and_bounded(registries):
    profile = registries.get("simulations", "customer_count_monte_carlo_v1")
    first = MonteCarloEngine().run(7931, profile)
    second = MonteCarloEngine().run(7931, profile)
    assert first == second
    counts = first["customer_count"]
    assert 7931 * 0.95 <= counts["minimum"] <= counts["p10"]
    assert counts["p10"] < counts["p50"] < counts["p90"]
    assert counts["p90"] <= counts["maximum"] <= 7931 * 1.10
    assert 0 <= counts["probability_above_baseline"] <= 1
    assert sum(item["count"] for item in first["histogram"]) == 10000
    assert first["random_seed"] == 42
    assert first["evidence"] == "assumption_based"
    assert first["historically_validated"] is False


def test_different_seed_changes_simulation(registries):
    profile = copy.deepcopy(
        registries.get("simulations", "customer_count_monte_carlo_v1")
    )
    first = MonteCarloEngine().run(7931, profile)
    profile["random_seed"] = 43
    second = MonteCarloEngine().run(7931, profile)
    assert first["customer_count"]["mean"] != second["customer_count"]["mean"]


def test_invalid_baseline_is_rejected(registries):
    profile = registries.get("simulations", "customer_count_monte_carlo_v1")
    with pytest.raises(CalculationUnavailable):
        MonteCarloEngine().run(-1, profile)
