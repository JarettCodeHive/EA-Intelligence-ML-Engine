"""Compile and execute generalized Growth contract-duration aggregates."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from ..config import RuntimeSettings, validate_identifier
from ..errors import ConfigurationError
from ..registry import RegistryStore
from .sql_safety import assert_read_only


class GrowthDurationRepository:
    def __init__(self, settings: RuntimeSettings, registries: RegistryStore):
        self.settings = settings
        self.registries = registries

    def execute(self, session: Any, plan: Mapping[str, Any]) -> dict[str, Any]:
        capability = self.registries.get(
            "capabilities", plan["scenario_capability_id"]
        )
        if capability["id"] != "growth_contract_duration":
            raise ConfigurationError(
                f"No data repository is implemented for {capability['id']}"
            )
        query = self.registries.get("queries", capability["query_id"])
        filter_sql, filter_parameters = self._compile_filters(plan["filters"])
        identifiers = {
            "source_table": self.settings.source_table,
            "customer_id_column": self.settings.customer_id_column,
            "tcv_column": self.settings.tcv_column,
            "acv_column": self.settings.acv_column,
            "duration_column": self.settings.duration_column,
            "term_start_column": self.settings.term_start_column,
            "term_end_column": self.settings.term_end_column,
            "category_column": self.settings.category_column,
            "service_flag_column": self.settings.service_flag_column,
            "filter_clauses": filter_sql,
        }
        baseline_sql = self._sql(query["baseline_sql"]).format(**identifiers)
        quality_sql = self._sql(query["quality_sql"]).format(**identifiers)
        assert_read_only(baseline_sql)
        assert_read_only(quality_sql)

        lever = plan["levers"][capability["lever"]]
        baseline_months = lever["baseline_months"]
        target_months = lever["target_months"]
        tolerance = float(capability["duration_tolerance_months"])
        population_parameters = [
            self.settings.category_value,
            self.settings.service_flag_value,
            *filter_parameters,
        ]
        baseline_rows = session.query(
            baseline_sql,
            [*population_parameters, baseline_months, tolerance],
        )
        quality_rows = session.query(
            quality_sql,
            [
                *population_parameters,
                baseline_months,
                tolerance,
                target_months,
                tolerance,
            ],
        )
        return {
            "baseline_rows": baseline_rows,
            "quality": quality_rows[0] if quality_rows else {},
            "query_provenance": {
                "query_id": query["id"],
                "query_version": query["version"],
                "source_table": self.settings.source_table,
                "raw_rows_returned": False,
                "read_only": True,
            },
        }

    def _compile_filters(
        self, filters: Mapping[str, Any]
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        parameters: list[Any] = []
        for filter_id, value in filters.items():
            definition = self.registries.get("filters", filter_id)
            column = validate_identifier(definition["column"])
            clauses.append(f"AND {column} = %s")
            parameters.append(value)
        return "\n      ".join(clauses), parameters

    def _sql(self, filename: str) -> str:
        candidate = (self.settings.sql_dir / filename).resolve()
        try:
            candidate.relative_to(self.settings.sql_dir.resolve())
        except ValueError as exc:
            raise ConfigurationError(f"SQL path escapes configured directory: {filename}") from exc
        if not candidate.is_file():
            raise ConfigurationError(f"Registered SQL file does not exist: {candidate}")
        return candidate.read_text(encoding="utf-8")
