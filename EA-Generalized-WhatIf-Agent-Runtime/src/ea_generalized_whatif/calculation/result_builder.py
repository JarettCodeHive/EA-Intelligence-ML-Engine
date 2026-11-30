"""Build a governed result contract from aggregate inputs and approved formulas."""

from __future__ import annotations

from typing import Any, Mapping

from ..errors import CalculationUnavailable
from ..registry import RegistryStore
from .formula_engine import FormulaEngine
from .locked_result import LockedResult
from .monte_carlo import MonteCarloEngine


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def _percent_change(baseline: float | None, scenario: float | None) -> float | None:
    if baseline is None or scenario is None or abs(baseline) <= 1e-12:
        return None
    return (scenario / baseline - 1.0) * 100.0


def _direction(delta: float | None) -> str | None:
    if delta is None:
        return None
    if delta > 0:
        return "increase"
    if delta < 0:
        return "decrease"
    return "no_change"


def _money(value: float | None) -> str:
    return "Unavailable" if value is None else f"${value:,.2f}"


def _count(value: float | int | None) -> str:
    return "Unavailable" if value is None else f"{value:,.2f}".rstrip("0").rstrip(".")


def _percent(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:,.2f}%"


class ResultBuilder:
    def __init__(
        self,
        registries: RegistryStore,
        formulas: FormulaEngine,
        simulations: MonteCarloEngine | None = None,
    ):
        self.registries = registries
        self.formulas = formulas
        self.simulations = simulations or MonteCarloEngine()

    def build(
        self,
        question: str,
        plan: Mapping[str, Any],
        data: Mapping[str, Any],
        assumptions: Mapping[str, Any] | None = None,
        assumption_context: Mapping[str, Any] | None = None,
    ) -> LockedResult:
        assumptions = dict(assumptions or {})
        assumption_context = dict(assumption_context or {})
        capability = self.registries.get(
            "capabilities", plan["scenario_capability_id"]
        )
        policy = plan["customer_policy"]
        baselines = {
            row["customer_policy"]: self._normalize_baseline(row)
            for row in data["baseline_rows"]
        }
        selected = baselines.get(policy) or self._empty_baseline(policy)
        lever = plan["levers"][capability["lever"]]
        source_months = float(lever["baseline_months"])
        target_months = float(lever["target_months"])
        formula_ids = set(plan["formula_ids"])
        provenance: list[dict[str, Any]] = []
        simulation_provenance: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}

        if "number_of_customers" in plan["metrics"]:
            metrics["number_of_customers"] = self._customer_count(
                selected,
                assumptions,
                formula_ids,
                capability["formula_roles"]["percentage_adjustment"],
                assumption_context,
                provenance,
            )
            if assumption_context.get("source") == "registry_default":
                simulation_profile = self.registries.simulation_profile_for(
                    capability["id"]
                )
                if (
                    simulation_profile
                    and simulation_profile["metric_id"] == "number_of_customers"
                    and simulation_profile["assumption_profile_id"]
                    == assumption_context.get("profile_id")
                ):
                    simulation = self.simulations.run(
                        selected["customer_count"], simulation_profile
                    )
                    metrics["number_of_customers"]["monte_carlo"] = simulation
                    simulation_provenance.append(
                        {
                            "simulation_id": simulation_profile["id"],
                            "version": simulation_profile["version"],
                            "metric": simulation_profile["metric_id"],
                            "assumption_profile_id": simulation_profile[
                                "assumption_profile_id"
                            ],
                            "iterations": simulation_profile["iterations"],
                            "random_seed": simulation_profile["random_seed"],
                            "evidence_type": simulation_profile["evidence_type"],
                            "historically_validated": simulation_profile[
                                "historically_validated"
                            ],
                        }
                    )
        if "customer_size" in plan["metrics"]:
            metrics["customer_size"] = self._customer_size(
                selected,
                source_months,
                target_months,
                assumptions,
                formula_ids,
                capability["formula_roles"]["duration_normalization"],
                capability["formula_roles"]["percentage_adjustment"],
                float(capability["annualization_months"]),
                provenance,
            )

        quality = self._normalize_quality(data.get("quality", {}))
        limitations = [
            "The source-row grain and deduplication key require data-owner confirmation.",
            "TCV, ACV, customer, duration, population and customer-policy definitions are provisional until approved by their business owners.",
            "Duration value normalization assumes value changes linearly with contract duration.",
        ]
        if quality["target_duration_rows"] == 0:
            limitations.append(
                "No historical rows match the requested target duration within the configured tolerance; behavioral response is not historically validated."
            )
        if quality["duration_date_mismatch_rows"] > 0:
            limitations.append(
                "Some duration-field values conflict with durations derived from term dates."
            )
        if assumption_context.get("source") == "registry_default":
            limitations.append(
                "Customer-count scenario values use a registry-approved POC sensitivity assumption, not historical evidence or an ML prediction."
            )
            if simulation_provenance:
                limitations.append(
                    "Monte Carlo percentiles represent uncertainty within the approved assumption distribution; they do not make the customer-count result historically validated."
                )
        unavailable = [
            metric_id
            for metric_id, value in metrics.items()
            if value.get("scenario", {}).get("evidence") == "unavailable"
        ]
        payload = {
            "status": "partial" if unavailable else "complete",
            "question": question,
            "scenario": {
                "capability_id": capability["id"],
                "capability_version": capability["version"],
                "lens": capability["lens"],
                "lever": capability["lever"],
                "baseline_duration_months": source_months,
                "target_duration_months": target_months,
                "baseline_duration_years": source_months / 12.0,
                "target_duration_years": target_months / 12.0,
                "customer_policy": policy,
            },
            "filters": dict(plan["filters"]),
            "metrics": metrics,
            "baseline_by_customer_policy": baselines,
            "formula_provenance": provenance,
            "simulation_provenance": simulation_provenance,
            "assumptions": assumptions,
            "assumption_context": assumption_context,
            "limitations": limitations,
            "data_quality": quality,
            "query_provenance": data["query_provenance"],
            "registry_fingerprint": self.registries.fingerprint,
            "unavailable_scenario_metrics": unavailable,
        }
        return LockedResult.create(payload)

    def _customer_count(
        self,
        baseline: Mapping[str, Any],
        assumptions: Mapping[str, Any],
        formula_ids: set[str],
        percentage_formula_id: str,
        assumption_context: Mapping[str, Any],
        provenance: list[dict[str, Any]],
    ) -> dict[str, Any]:
        observed = int(baseline["customer_count"])
        change = assumptions.get("customer_count_change_pct")
        if change is None:
            return {
                "label": "Number of Customers",
                "unit": "customers",
                "baseline": {"value": observed, "evidence": "observed"},
                "scenario": {
                    "value": None,
                    "evidence": "unavailable",
                    "reason": "No approved behavioral assumption or predictive model was supplied.",
                },
                "delta": {
                    "absolute": None,
                    "absolute_magnitude": None,
                    "percent": None,
                    "percent_magnitude": None,
                    "direction": None,
                },
                "presentation": {
                    "baseline": _count(observed),
                    "scenario": "Unavailable",
                    "change": "Unavailable",
                },
            }
        if percentage_formula_id not in formula_ids:
            raise CalculationUnavailable(
                "Customer-count assumption requires the registered percentage-adjustment formula"
            )
        scenario, formula = self.formulas.execute(
            percentage_formula_id,
            {"baseline_value": observed, "change_percent": float(change)},
        )
        provenance.append({**formula, "metric": "number_of_customers"})
        result = {
            "label": "Number of Customers",
            "unit": "customers",
            "baseline": {"value": observed, "evidence": "observed"},
            "scenario": {"value": scenario, "evidence": "assumption_based"},
            "delta": {
                "absolute": scenario - observed,
                "absolute_magnitude": abs(scenario - observed),
                "percent": float(change),
                "percent_magnitude": abs(float(change)),
                "direction": _direction(scenario - observed),
            },
            "presentation": {
                "baseline": _count(observed),
                "scenario": _count(scenario),
                "change": f"{_direction(scenario - observed)} {_count(abs(scenario - observed))} ({_percent(abs(float(change)))})",
            },
        }
        cases = assumption_context.get("cases") or []
        if cases:
            scenario_range = []
            for case in cases:
                case_value, case_formula = self.formulas.execute(
                    percentage_formula_id,
                    {
                        "baseline_value": observed,
                        "change_percent": float(case["value"]),
                    },
                )
                provenance.append(
                    {
                        **case_formula,
                        "metric": "number_of_customers",
                        "assumption_case_id": case["id"],
                    }
                )
                scenario_range.append(
                    {
                        "case_id": case["id"],
                        "label": case["label"],
                        "change_percent": float(case["value"]),
                        "scenario_value": case_value,
                        "evidence": "assumption_based",
                        "presentation": _count(case_value),
                    }
                )
            result["assumption_range"] = scenario_range
        return result

    def _customer_size(
        self,
        baseline: Mapping[str, Any],
        source_months: float,
        target_months: float,
        assumptions: Mapping[str, Any],
        formula_ids: set[str],
        duration_formula_id: str,
        percentage_formula_id: str,
        annualization_months: float,
        provenance: list[dict[str, Any]],
    ) -> dict[str, Any]:
        baseline_size = baseline["average_tcv_per_customer_usd"]
        if baseline_size is None:
            return {
                "label": "Customer Size",
                "unit": "USD per customer",
                "baseline": {"value": None, "evidence": "unavailable"},
                "scenario": {
                    "value": None,
                    "evidence": "unavailable",
                    "reason": "No eligible baseline TCV is available.",
                },
                "delta": {
                    "absolute": None,
                    "absolute_magnitude": None,
                    "percent": None,
                    "percent_magnitude": None,
                    "direction": None,
                },
                "presentation": {
                    "baseline": "Unavailable",
                    "scenario": "Unavailable",
                    "change": "Unavailable",
                },
            }
        if duration_formula_id not in formula_ids:
            raise CalculationUnavailable(
                "Customer-size calculation requires the registered duration-normalization formula"
            )
        target_size, target_formula = self.formulas.execute(
            duration_formula_id,
            {
                "value_usd": baseline_size,
                "source_duration_months": source_months,
                "target_duration_months": target_months,
            },
        )
        provenance.append({**target_formula, "metric": "customer_size"})
        evidence = "calculated"
        size_change = assumptions.get("customer_size_change_pct")
        if size_change is not None:
            if percentage_formula_id not in formula_ids:
                raise CalculationUnavailable(
                    "Customer-size assumption requires the registered percentage-adjustment formula"
                )
            target_size, adjustment = self.formulas.execute(
                percentage_formula_id,
                {
                    "baseline_value": target_size,
                    "change_percent": float(size_change),
                },
            )
            provenance.append({**adjustment, "metric": "customer_size"})
            evidence = "assumption_based"

        baseline_annualized, annual_baseline_formula = self.formulas.execute(
            duration_formula_id,
            {
                "value_usd": baseline_size,
                "source_duration_months": source_months,
                "target_duration_months": annualization_months,
            },
        )
        target_annualized, annual_target_formula = self.formulas.execute(
            duration_formula_id,
            {
                "value_usd": target_size,
                "source_duration_months": target_months,
                "target_duration_months": annualization_months,
            },
        )
        provenance.extend(
            [
                {**annual_baseline_formula, "metric": "baseline_annualized_customer_size"},
                {**annual_target_formula, "metric": "target_annualized_customer_size"},
            ]
        )
        absolute_delta = target_size - baseline_size
        percent_delta = _percent_change(baseline_size, target_size)
        annualized_delta = _percent_change(baseline_annualized, target_annualized)
        return {
            "label": "Customer Size",
            "unit": "USD per customer",
            "baseline": {"value": baseline_size, "evidence": "calculated"},
            "scenario": {"value": target_size, "evidence": evidence},
            "delta": {
                "absolute": absolute_delta,
                "absolute_magnitude": abs(absolute_delta),
                "percent": percent_delta,
                "percent_magnitude": None if percent_delta is None else abs(percent_delta),
                "direction": _direction(absolute_delta),
            },
            "annualized_comparison": {
                "baseline": baseline_annualized,
                "scenario": target_annualized,
                "delta_percent": annualized_delta,
                "delta_percent_magnitude": None
                if annualized_delta is None
                else abs(annualized_delta),
                "direction": _direction(target_annualized - baseline_annualized),
                "evidence": evidence,
            },
            "presentation": {
                "baseline": _money(baseline_size),
                "scenario": _money(target_size),
                "change": f"{_direction(absolute_delta)} {_money(abs(absolute_delta))} ({_percent(None if percent_delta is None else abs(percent_delta))})",
                "annualized_baseline": _money(baseline_annualized),
                "annualized_scenario": _money(target_annualized),
                "annualized_change": _percent(annualized_delta),
            },
        }

    @staticmethod
    def _normalize_baseline(row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "customer_policy": row["customer_policy"],
            "customer_count": int(row.get("customer_count") or 0),
            "total_tcv_usd": _number(row.get("total_tcv_usd")),
            "average_tcv_per_customer_usd": _number(
                row.get("average_tcv_per_customer_usd")
            ),
            "total_acv_usd": _number(row.get("total_acv_usd")),
            "average_acv_per_customer_usd": _number(
                row.get("average_acv_per_customer_usd")
            ),
            "eligible_source_rows": int(row.get("eligible_source_rows") or 0),
            "valid_term_date_row_coverage_pct": _number(
                row.get("valid_term_date_row_coverage_pct")
            ),
        }

    @staticmethod
    def _empty_baseline(policy: str) -> dict[str, Any]:
        return {
            "customer_policy": policy,
            "customer_count": 0,
            "total_tcv_usd": None,
            "average_tcv_per_customer_usd": None,
            "total_acv_usd": None,
            "average_acv_per_customer_usd": None,
            "eligible_source_rows": 0,
            "valid_term_date_row_coverage_pct": None,
        }

    @staticmethod
    def _normalize_quality(row: Mapping[str, Any]) -> dict[str, int]:
        fields = (
            "rows_after_population_filters",
            "identified_customers",
            "baseline_duration_rows",
            "target_duration_rows",
            "duration_date_mismatch_rows",
            "missing_duration_rows",
            "blank_opportunity_status_rows",
            "remove_action_rows",
            "cancel_action_rows",
            "null_tcv_rows",
            "zero_tcv_rows",
            "negative_tcv_rows",
        )
        return {field: int(row.get(field) or 0) for field in fields}
