"""Allowlisted filter compilation for governed scenario queries."""

from __future__ import annotations

from typing import Any, Mapping


ALLOWED_FILTERS = {
    "fiscal_year": "FISCAL_YEAR",
    "fiscal_quarter_id": "FISCAL_QUARTER_ID",
    "fiscal_period_id": "FISCAL_PERIOD_ID",
    "region": "REGION",
    "federal": "US_FEDERAL_GOVT_ORDER_FLG",
    "country_code": "COUNTRY_CODE",
    "product_portfolio": "CX_PRODUCT_PORTFOLIO",
    "product_category": "CX_PRODUCT_CATEGORY",
    "product": "CX_PRODUCT",
}


def compile_filters(filters: Mapping[str, Any]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    parameters: list[Any] = []
    for name, value in filters.items():
        if value is None:
            continue
        try:
            column = ALLOWED_FILTERS[name]
        except KeyError as exc:
            allowed = ", ".join(sorted(ALLOWED_FILTERS))
            raise ValueError(f"Unsupported filter {name!r}; allowed: {allowed}") from exc
        clauses.append(f"AND {column} = %s")
        parameters.append(value)
    return "\n        ".join(clauses), parameters

