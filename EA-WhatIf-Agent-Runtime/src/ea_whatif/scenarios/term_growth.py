"""Three-year-to-one-year Growth scenario with Snowflake pushdown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..config import Settings
from ..evidence import EvidenceType
from ..filters import compile_filters
from .base import Scenario


ROOT = Path(__file__).resolve().parents[3]


def _read_sql(name: str) -> str:
    return (ROOT / "sql" / name).read_text(encoding="utf-8")


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def _pct_change(baseline: float, scenario: float) -> float | None:
    if abs(baseline) <= 1e-12:
        return None
    return (scenario / baseline - 1.0) * 100.0


class TermGrowthScenario(Scenario):
    key = "term_duration_growth"
    description = (
        "Reduce minimum term from three years to one year; report Growth using "
        "customer count and customer size only."
    )

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings

    def _settings(self) -> Settings:
        return self.settings or Settings.from_env()

    def _queries(
        self, filters: Mapping[str, Any], target_days: int
    ) -> tuple[tuple[str, list[Any]], tuple[str, list[Any]]]:
        settings = self._settings()
        filter_sql, filter_parameters = compile_filters(filters)
        identifiers = {
            "source_table": settings.source_table,
            "customer_id_column": settings.customer_id_column,
            "tcv_column": settings.tcv_column,
            "acv_column": settings.acv_column,
            "filter_clauses": filter_sql,
        }
        baseline = _read_sql("term_growth_baseline.sql").format(**identifiers)
        quality = _read_sql("term_growth_quality.sql").format(**identifiers)
        baseline_parameters = [
            target_days,
            "Enterprise Agreement 3.0",
            "N",
            *filter_parameters,
        ]
        quality_parameters = [
            "Enterprise Agreement 3.0",
            "N",
            *filter_parameters,
        ]
        return (baseline, baseline_parameters), (quality, quality_parameters)

    def execute(
        self,
        query_client: Any,
        filters: Mapping[str, Any],
        assumptions: Mapping[str, Any],
    ) -> dict[str, Any]:
        target_days = int(assumptions.get("target_days", 365))
        if target_days <= 0 or target_days > 366:
            raise ValueError("target_days must be between 1 and 366")
        customer_policy = assumptions.get("customer_policy", "all_identified")
        allowed_policies = {"all_identified", "nonzero_tcv", "positive_tcv"}
        if customer_policy not in allowed_policies:
            raise ValueError(
                f"Unsupported customer policy {customer_policy!r}; "
                f"allowed: {', '.join(sorted(allowed_policies))}"
            )

        (baseline_sql, baseline_params), (quality_sql, quality_params) = self._queries(
            filters, target_days
        )
        baseline_rows = query_client.query(baseline_sql, baseline_params)
        quality_rows = query_client.query(quality_sql, quality_params)
        baselines = {row["customer_policy"]: self._normalize_baseline(row) for row in baseline_rows}
        selected = baselines.get(customer_policy)
        if not selected:
            selected = {
                "customer_policy": customer_policy,
                "customer_count": 0,
                "total_tcv_usd": None,
                "average_tcv_per_customer_usd": None,
                "total_acv_column_usd": None,
                "average_acv_column_per_customer_usd": None,
                "total_one_year_value_usd": None,
                "average_one_year_value_per_customer_usd": None,
                "customers_with_one_year_value": 0,
                "one_year_value_customer_coverage_pct": None,
                "daily_proration_row_coverage_pct": None,
            }
        quality = quality_rows[0] if quality_rows else {}
        scenario = self._calculate_scenario(selected, assumptions)
        settings = self._settings()

        warnings = [
            "The source-row grain and deduplication key require data-owner confirmation.",
            f"{settings.tcv_column} is a provisional TCV mapping for this scenario.",
            "Status/action inclusion and null, zero-dollar and negative-dollar rules require approval.",
        ]
        if int(quality.get("confirmed_one_year_by_field_and_dates") or 0) == 0:
            warnings.append(
                "No one-year row is confirmed by both duration and term dates; "
                "customer response cannot be learned directly from this population."
            )
        if int(quality.get("duration_date_mismatch_rows") or 0) > 0:
            warnings.append(
                "Some duration values conflict with term dates; the authoritative "
                "duration definition requires confirmation."
            )
        coverage = selected.get("one_year_value_customer_coverage_pct")
        if coverage is None or float(coverage) < 100.0:
            warnings.append(
                "The calculated one-year customer size excludes customers without "
                "usable term dates; review the reported coverage before use."
            )

        return {
            "scenario": {
                "key": self.key,
                "question": "What if the minimum duration is reduced from 3 years to 1 year?",
                "lens": "Growth",
                "metrics": ["number_of_customers", "customer_size"],
                "target_days": target_days,
            },
            "source": {
                "type": "snowflake_aggregate",
                "table": settings.source_table,
                "raw_records_returned_to_agent": False,
            },
            "filters": dict(filters),
            "metric_mapping": {
                "customer_id": settings.customer_id_column,
                "tcv": settings.tcv_column,
                "acv": settings.acv_column,
                "customer_size": "total eligible customer TCV / eligible customer count",
                "day_count": "inclusive start and end dates (provisional)",
            },
            "baseline_by_customer_policy": baselines,
            "selected_baseline": selected,
            "evidence_classification": {
                "customer_count": EvidenceType.OBSERVED.value,
                "total_tcv_usd": EvidenceType.OBSERVED.value,
                "average_tcv_per_customer_usd": EvidenceType.CALCULATED.value,
                "one_year_value_usd": EvidenceType.CALCULATED.value,
                "data_quality_counts": EvidenceType.OBSERVED.value,
                "scenario_behavior": scenario["status"],
            },
            "quality": self._normalize_quality(quality),
            "scenario_estimate": scenario,
            "warnings": warnings,
        }

    @staticmethod
    def _normalize_baseline(row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "customer_policy": row["customer_policy"],
            "customer_count": int(row["customer_count"] or 0),
            "total_tcv_usd": _number(row.get("total_tcv_usd")),
            "average_tcv_per_customer_usd": _number(
                row.get("avg_tcv_per_customer_usd")
            ),
            "total_acv_column_usd": _number(row.get("total_acv_column_usd")),
            "average_acv_column_per_customer_usd": _number(
                row.get("avg_acv_column_per_customer_usd")
            ),
            "total_one_year_value_usd": _number(row.get("total_one_year_value_usd")),
            "average_one_year_value_per_customer_usd": _number(
                row.get("avg_one_year_value_per_customer_usd")
            ),
            "customers_with_one_year_value": int(
                row.get("customers_with_one_year_value") or 0
            ),
            "one_year_value_customer_coverage_pct": _number(
                row.get("one_year_value_customer_coverage_pct")
            ),
            "daily_proration_row_coverage_pct": _number(
                row.get("daily_proration_row_coverage_pct")
            ),
        }

    @staticmethod
    def _normalize_quality(row: Mapping[str, Any]) -> dict[str, int]:
        fields = (
            "rows_after_filters",
            "identified_customers",
            "duration_field_near_12_months",
            "date_confirmed_near_one_year",
            "confirmed_one_year_by_field_and_dates",
            "date_confirmed_near_three_years",
            "duration_date_mismatch_rows",
            "blank_opportunity_status_rows",
            "remove_action_rows",
            "cancel_action_rows",
            "zero_tcv_rows",
            "negative_tcv_rows",
        )
        return {field: int(row.get(field) or 0) for field in fields}

    @staticmethod
    def _calculate_scenario(
        baseline: Mapping[str, Any], assumptions: Mapping[str, Any]
    ) -> dict[str, Any]:
        count_pct = assumptions.get("customer_count_change_pct")
        size_pct = assumptions.get("customer_size_change_pct")
        if count_pct is None and size_pct is None:
            return {
                "status": EvidenceType.UNAVAILABLE.value,
                "customer_count": None,
                "customer_size": None,
                "reason": "No approved customer behavior assumptions or validated prediction were supplied.",
            }

        count_pct = float(count_pct or 0.0)
        size_pct = float(size_pct or 0.0)
        count = float(baseline.get("customer_count") or 0.0)
        size = baseline.get("average_one_year_value_per_customer_usd")
        if size is None:
            return {
                "status": EvidenceType.UNAVAILABLE.value,
                "reason": "No annualized customer-size basis is available.",
            }
        size = float(size)
        scenario_count = count * (1.0 + count_pct / 100.0)
        scenario_size = size * (1.0 + size_pct / 100.0)
        baseline_combined = count * size
        scenario_combined = scenario_count * scenario_size
        return {
            "status": EvidenceType.ASSUMPTION_BASED.value,
            "assumptions": {
                "customer_count_change_pct": count_pct,
                "customer_size_change_pct": size_pct,
            },
            "number_of_customers": {
                "baseline": count,
                "scenario_expected": scenario_count,
                "change_expected": scenario_count - count,
                "evidence": EvidenceType.ASSUMPTION_BASED.value,
            },
            "customer_size": {
                "baseline_annualized_usd": size,
                "scenario_annualized_usd": scenario_size,
                "change_usd": scenario_size - size,
                "evidence": EvidenceType.ASSUMPTION_BASED.value,
            },
            "combined_annualized_growth": {
                "baseline_usd": baseline_combined,
                "scenario_usd": scenario_combined,
                "change_pct": _pct_change(baseline_combined, scenario_combined),
                "evidence": EvidenceType.ASSUMPTION_BASED.value,
            },
        }

    def explanation_prompt(self, result: Mapping[str, Any]) -> str:
        payload = json.dumps(result, indent=2, default=str)
        return f"""You are explaining a governed EA what-if calculation.

Use only the supplied result contract. Do not recalculate or invent values.
Explain only the Growth lens, number of customers, and customer size.
Separate mechanical one-year value normalization from behavioral assumptions.
State the evidence type beside every important number.
Use plain business language and disclose all warnings.

RESULT CONTRACT:
{payload}
"""
