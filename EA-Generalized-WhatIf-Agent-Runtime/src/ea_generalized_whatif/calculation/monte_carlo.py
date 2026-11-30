"""Reproducible assumption-based Monte Carlo sensitivity analysis."""

from __future__ import annotations

import math
import random
import statistics
from typing import Any, Mapping

from ..errors import CalculationUnavailable


def _quantile(sorted_values: list[float], probability: float) -> float:
    if not sorted_values:
        raise CalculationUnavailable("Monte Carlo simulation produced no values")
    position = (len(sorted_values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def _histogram(values: list[float], bins: int) -> list[dict[str, Any]]:
    minimum = min(values)
    maximum = max(values)
    if math.isclose(minimum, maximum):
        return [
            {
                "lower": minimum,
                "upper": maximum,
                "count": len(values),
                "probability": 1.0,
            }
        ]
    width = (maximum - minimum) / bins
    counts = [0] * bins
    for value in values:
        index = min(int((value - minimum) / width), bins - 1)
        counts[index] += 1
    return [
        {
            "lower": minimum + index * width,
            "upper": minimum + (index + 1) * width,
            "count": count,
            "probability": count / len(values),
        }
        for index, count in enumerate(counts)
    ]


class MonteCarloEngine:
    def run(
        self, baseline_customer_count: float, profile: Mapping[str, Any]
    ) -> dict[str, Any]:
        baseline = float(baseline_customer_count)
        if not math.isfinite(baseline) or baseline < 0:
            raise CalculationUnavailable(
                "Monte Carlo baseline customer count must be finite and non-negative"
            )
        distribution = profile["distribution"]
        if distribution["type"] != "triangular":
            raise CalculationUnavailable("Unsupported Monte Carlo distribution")
        iterations = int(profile["iterations"])
        seed = int(profile["random_seed"])
        generator = random.Random(seed)
        minimum = float(distribution["minimum_change_pct"])
        mode = float(distribution["most_likely_change_pct"])
        maximum = float(distribution["maximum_change_pct"])
        sampled_changes = [
            generator.triangular(minimum, maximum, mode)
            for _ in range(iterations)
        ]
        customer_counts = [
            baseline * (1.0 + change / 100.0) for change in sampled_changes
        ]
        sorted_counts = sorted(customer_counts)
        sorted_changes = sorted(sampled_changes)
        probability_above = (
            sum(value > baseline for value in customer_counts) / iterations
        )
        p10 = _quantile(sorted_counts, 0.10)
        p50 = _quantile(sorted_counts, 0.50)
        p90 = _quantile(sorted_counts, 0.90)
        mean = statistics.fmean(customer_counts)
        return {
            "simulation_id": profile["id"],
            "simulation_version": profile["version"],
            "method": "monte_carlo",
            "distribution": {
                "type": "triangular",
                "minimum_change_pct": minimum,
                "most_likely_change_pct": mode,
                "maximum_change_pct": maximum,
            },
            "iterations": iterations,
            "random_seed": seed,
            "percentile_levels": [10, 50, 90],
            "customer_count": {
                "minimum": min(customer_counts),
                "p10": p10,
                "p50": p50,
                "mean": mean,
                "p90": p90,
                "maximum": max(customer_counts),
                "probability_above_baseline": probability_above,
            },
            "change_percent": {
                "p10": _quantile(sorted_changes, 0.10),
                "p50": _quantile(sorted_changes, 0.50),
                "mean": statistics.fmean(sampled_changes),
                "p90": _quantile(sorted_changes, 0.90),
            },
            "histogram": _histogram(
                customer_counts, int(profile["histogram_bins"])
            ),
            "presentation": {
                "p10": f"{p10:,.2f}",
                "p50": f"{p50:,.2f}",
                "mean": f"{mean:,.2f}",
                "p90": f"{p90:,.2f}",
                "probability_above_baseline": f"{probability_above * 100:,.2f}%",
            },
            "evidence": profile["evidence_type"],
            "historically_validated": bool(profile["historically_validated"]),
            "production_ratification_required": bool(
                profile.get("production_ratification_required", False)
            ),
        }
