#!/usr/bin/env python3
"""Deterministic calculations for the EA three-year-to-one-year scenario.

This script deliberately does not predict a customer-count response. It profiles
the supplied CSV, calculates observed baselines and one-year value equivalents,
and applies explicit scenario assumptions when they are supplied by the caller.
The local chat agent uses the JSON output as grounded numerical context.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DEFAULT_TCV_COLUMN = "BOOKINGS_NET_PRICE_USD_AMT"
DEFAULT_ACV_COLUMN = "ANNUALIZED_NET_PRICE_USD_AMT"
DEFAULT_EA_CATEGORY = "Enterprise Agreement 3.0"
DEFAULT_SERVICE_FLAG = "N"
EPSILON = 1e-9


def parse_number(value: str) -> Optional[float]:
    try:
        number = float((value or "").strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def parse_date(value: str) -> Optional[date]:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def clean_text(value: str) -> str:
    return (value or "").strip()


def round_number(value: Optional[float], digits: int = 6) -> Optional[float]:
    return None if value is None else round(value, digits)


def percent_change(baseline: float, scenario: float) -> Optional[float]:
    if abs(baseline) <= EPSILON:
        return None
    return (scenario / baseline - 1.0) * 100.0


def load_rows(path: Path) -> tuple[List[str], List[Dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def apply_filters(rows: Iterable[Dict[str, str]], args: argparse.Namespace):
    selected = []
    for row in rows:
        if args.ea_category and clean_text(row.get("EA_CATEGORY", "")) != args.ea_category:
            continue
        if args.service_flag and clean_text(row.get("SERVICE_FLG", "")) != args.service_flag:
            continue
        if args.fiscal_year and clean_text(row.get("FISCAL_YEAR", "")) != args.fiscal_year:
            continue
        if args.region and clean_text(row.get("REGION", "")) != args.region:
            continue
        if args.federal != "ALL" and clean_text(
            row.get("US_FEDERAL_GOVT_ORDER_FLG", "")
        ) != args.federal:
            continue
        selected.append(row)
    return selected


def customer_is_known(customer_id: str) -> bool:
    return bool(customer_id) and customer_id.upper() not in {"UNKNOWN", "NULL", "NONE"}


def customer_groups(
    rows: Iterable[Dict[str, str]], tcv_column: str, acv_column: str, target_days: int
) -> Dict[str, Dict[str, float]]:
    groups: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {
            "tcv": 0.0,
            "acv": 0.0,
            "prorated_one_year": 0.0,
            "prorated_rows": 0.0,
            "rows": 0.0,
        }
    )
    for row in rows:
        customer_id = clean_text(row.get("CAV_END_CUSTOMER_BU_ID", ""))
        if not customer_is_known(customer_id):
            continue
        group = groups[customer_id]
        group["rows"] += 1
        tcv = parse_number(row.get(tcv_column, ""))
        acv = parse_number(row.get(acv_column, ""))
        if tcv is not None:
            group["tcv"] += tcv
        if acv is not None:
            group["acv"] += acv

        start = parse_date(row.get("TERM_START_DATE", ""))
        end = parse_date(row.get("TERM_END_DATE", ""))
        if tcv is not None and start and end and end >= start:
            # Business confirmation is still required for the inclusive convention.
            contract_days = (end - start).days + 1
            group["prorated_one_year"] += tcv / contract_days * target_days
            group["prorated_rows"] += 1
    return groups


def population_summary(groups: Dict[str, Dict[str, float]], policy: str) -> Dict[str, Any]:
    if policy == "all_identified":
        chosen = list(groups.values())
    elif policy == "nonzero_tcv":
        chosen = [g for g in groups.values() if abs(g["tcv"]) > EPSILON]
    elif policy == "positive_tcv":
        chosen = [g for g in groups.values() if g["tcv"] > EPSILON]
    else:  # defensive; argparse constrains this
        raise ValueError(f"Unknown customer policy: {policy}")

    count = len(chosen)
    total_tcv = sum(g["tcv"] for g in chosen)
    total_acv = sum(g["acv"] for g in chosen)
    total_prorated = sum(g["prorated_one_year"] for g in chosen)
    rows = sum(g["rows"] for g in chosen)
    prorated_rows = sum(g["prorated_rows"] for g in chosen)
    return {
        "policy": policy,
        "customer_count": count,
        "total_tcv_usd": round_number(total_tcv),
        "average_tcv_per_customer_usd": round_number(total_tcv / count if count else None),
        "total_acv_column_usd": round_number(total_acv),
        "average_acv_column_per_customer_usd": round_number(
            total_acv / count if count else None
        ),
        "total_one_year_value_from_daily_proration_usd": round_number(total_prorated),
        "average_one_year_value_from_daily_proration_usd": round_number(
            total_prorated / count if count else None
        ),
        "daily_proration_row_coverage_pct": round_number(
            prorated_rows / rows * 100.0 if rows else None, 2
        ),
    }


def term_diagnostics(rows: Iterable[Dict[str, str]]) -> Dict[str, Any]:
    duration_counter: Counter[str] = Counter()
    duration_12_rows = 0
    date_one_year_rows = 0
    confirmed_one_year_rows = 0
    date_three_year_rows = 0
    duration_mismatch_rows = 0
    comparable_rows = 0

    for row in rows:
        raw_duration = clean_text(row.get("DV_CONTRACT_DURATION", ""))
        duration = parse_number(raw_duration)
        duration_counter[raw_duration or "<blank>"] += 1
        is_duration_12 = duration is not None and abs(duration - 12.0) < 0.01
        duration_12_rows += int(is_duration_12)

        start = parse_date(row.get("TERM_START_DATE", ""))
        end = parse_date(row.get("TERM_END_DATE", ""))
        if not start or not end or end < start:
            continue
        days = (end - start).days + 1
        is_date_one_year = 330 <= days <= 400
        is_date_three_year = 1000 <= days <= 1150
        date_one_year_rows += int(is_date_one_year)
        date_three_year_rows += int(is_date_three_year)
        confirmed_one_year_rows += int(is_duration_12 and is_date_one_year)

        if duration is not None and duration > 0:
            comparable_rows += 1
            date_months = days / 30.4375
            if abs(date_months - duration) > 2.0:
                duration_mismatch_rows += 1

    return {
        "dv_contract_duration_distribution": dict(duration_counter.most_common()),
        "rows_with_duration_field_near_12_months": duration_12_rows,
        "rows_with_dates_near_one_year": date_one_year_rows,
        "rows_confirmed_one_year_by_field_and_dates": confirmed_one_year_rows,
        "rows_with_dates_near_three_years": date_three_year_rows,
        "rows_compared_for_duration_consistency": comparable_rows,
        "rows_where_duration_differs_from_dates_by_more_than_2_months": duration_mismatch_rows,
    }


def category_counts(rows: Iterable[Dict[str, str]], column: str) -> Dict[str, int]:
    return dict(Counter(clean_text(r.get(column, "")) or "<blank>" for r in rows).most_common())


def scenario_summary(
    baseline: Dict[str, Any],
    count_change_pct: Optional[float],
    size_change_pct: Optional[float],
) -> Dict[str, Any]:
    if count_change_pct is None and size_change_pct is None:
        return {
            "status": "assumptions_required",
            "message": (
                "No customer-count or customer-size behavior assumption was supplied. "
                "A one-year customer response cannot be learned from this extract when "
                "there are no confirmed one-year examples."
            ),
        }

    count_change_pct = count_change_pct or 0.0
    size_change_pct = size_change_pct or 0.0
    baseline_count = float(baseline["customer_count"])
    baseline_size = baseline["average_one_year_value_from_daily_proration_usd"]
    if baseline_size is None:
        baseline_size = baseline["average_acv_column_per_customer_usd"]
    if baseline_size is None:
        return {
            "status": "unavailable",
            "message": "No annualized customer-size basis is available after filtering.",
        }

    scenario_count = baseline_count * (1.0 + count_change_pct / 100.0)
    scenario_size = baseline_size * (1.0 + size_change_pct / 100.0)
    baseline_annualized_value = baseline_count * baseline_size
    scenario_annualized_value = scenario_count * scenario_size
    return {
        "status": "assumption_based",
        "customer_count_change_assumption_pct": count_change_pct,
        "customer_size_change_assumption_pct": size_change_pct,
        "baseline_customer_count": round_number(baseline_count),
        "scenario_customer_count_expected": round_number(scenario_count),
        "customer_count_change_expected": round_number(scenario_count - baseline_count),
        "baseline_annualized_customer_size_usd": round_number(baseline_size),
        "scenario_annualized_customer_size_usd": round_number(scenario_size),
        "customer_size_change_usd": round_number(scenario_size - baseline_size),
        "combined_annualized_value_baseline_usd": round_number(baseline_annualized_value),
        "combined_annualized_value_scenario_usd": round_number(scenario_annualized_value),
        "combined_annualized_value_change_pct": round_number(
            percent_change(baseline_annualized_value, scenario_annualized_value)
        ),
        "classification": (
            "The arithmetic is deterministic, but the behavioral changes are explicit "
            "assumptions rather than validated predictions."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="data/term_deals.csv")
    parser.add_argument("--ea-category", default=DEFAULT_EA_CATEGORY)
    parser.add_argument("--service-flag", default=DEFAULT_SERVICE_FLAG)
    parser.add_argument("--fiscal-year")
    parser.add_argument("--region")
    parser.add_argument("--federal", choices=("ALL", "Y", "N"), default="ALL")
    parser.add_argument("--tcv-column", default=DEFAULT_TCV_COLUMN)
    parser.add_argument("--acv-column", default=DEFAULT_ACV_COLUMN)
    parser.add_argument("--target-days", type=int, default=365)
    parser.add_argument(
        "--customer-policy",
        choices=("all_identified", "nonzero_tcv", "positive_tcv"),
        default="all_identified",
    )
    parser.add_argument("--customer-count-change-pct", type=float)
    parser.add_argument("--customer-size-change-pct", type=float)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    path = Path(args.csv)
    columns, all_rows = load_rows(path)
    required = {
        "CAV_END_CUSTOMER_BU_ID",
        "TERM_START_DATE",
        "TERM_END_DATE",
        "DV_CONTRACT_DURATION",
        "EA_CATEGORY",
        "SERVICE_FLG",
        args.tcv_column,
        args.acv_column,
    }
    missing = sorted(required.difference(columns))
    if missing:
        raise SystemExit("CSV is missing required columns: " + ", ".join(missing))

    rows = apply_filters(all_rows, args)
    groups = customer_groups(rows, args.tcv_column, args.acv_column, args.target_days)
    policies = {
        policy: population_summary(groups, policy)
        for policy in ("all_identified", "nonzero_tcv", "positive_tcv")
    }
    selected_baseline = policies[args.customer_policy]
    terms = term_diagnostics(rows)

    warnings = []
    if len(all_rows) != 100:
        warnings.append(
            f"The file contains {len(all_rows)} rows; it is not a 100-row extract."
        )
    if not rows:
        warnings.append("No records remain after applying the selected filters.")
    if terms["rows_confirmed_one_year_by_field_and_dates"] == 0:
        warnings.append(
            "No one-year record is confirmed by both DV_CONTRACT_DURATION and the term dates."
        )
    if terms["rows_with_duration_field_near_12_months"] > 0 and terms[
        "rows_confirmed_one_year_by_field_and_dates"
    ] == 0:
        warnings.append(
            "Some rows say 12 months in DV_CONTRACT_DURATION, but their dates do not "
            "confirm a one-year contract. Do not use them as one-year evidence."
        )
    if terms["rows_where_duration_differs_from_dates_by_more_than_2_months"] > 0:
        warnings.append(
            "DV_CONTRACT_DURATION disagrees with term dates for some records; the "
            "authoritative duration definition requires data-owner confirmation."
        )
    if args.tcv_column == DEFAULT_TCV_COLUMN:
        warnings.append(
            "BOOKINGS_NET_PRICE_USD_AMT is the existing POC TCV definition, but the "
            "client/data owner must confirm it for this term scenario."
        )
    warnings.append(
        "Status/action inclusion rules and treatment of null, zero-dollar and "
        "negative-dollar customers remain business decisions."
    )

    result = {
        "scenario": {
            "question": "What if the minimum duration is reduced from 3 years to 1 year?",
            "lens": "Growth",
            "reported_metrics": ["number_of_customers", "customer_size"],
            "target_days": args.target_days,
        },
        "source": {
            "csv": str(path),
            "rows_in_file": len(all_rows),
            "columns_in_file": len(columns),
            "rows_after_filters": len(rows),
        },
        "filters": {
            "ea_category": args.ea_category,
            "service_flag": args.service_flag,
            "fiscal_year": args.fiscal_year,
            "region": args.region,
            "federal": args.federal,
        },
        "metric_mapping": {
            "customer_id": "CAV_END_CUSTOMER_BU_ID",
            "tcv_column": args.tcv_column,
            "acv_column": args.acv_column,
            "customer_size_definition": "total eligible TCV / distinct eligible customers",
            "day_count_convention": "inclusive start and end dates (provisional)",
        },
        "baseline_by_customer_policy": policies,
        "selected_customer_policy": args.customer_policy,
        "selected_baseline": selected_baseline,
        "term_evidence": terms,
        "quality_context": {
            "opportunity_status_distribution": category_counts(rows, "OPPORTUNITY_STATUS_CODE"),
            "action_distribution": category_counts(rows, "ACTION_CD"),
            "transaction_type_distribution": category_counts(
                rows, "BKGS_MEASURE_TRANS_TYPE_CODE"
            ),
        },
        "scenario_estimate": scenario_summary(
            selected_baseline,
            args.customer_count_change_pct,
            args.customer_size_change_pct,
        ),
        "warnings": warnings,
    }
    print(json.dumps(result, indent=2, sort_keys=False))


if __name__ == "__main__":
    main()
