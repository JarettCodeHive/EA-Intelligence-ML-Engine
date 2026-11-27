import unittest

from ea_whatif.config import Settings
from ea_whatif.scenarios.term_growth import TermGrowthScenario


def settings() -> Settings:
    return Settings(
        account="example",
        user="tester",
        authenticator="externalbrowser",
        role="ROLE",
        warehouse="WH",
        database="DB",
        schema="SCHEMA",
        source_table="DB.SCHEMA.SOURCE",
        agent_name="DB.SCHEMA.AGENT",
        account_url="https://example.snowflakecomputing.com",
        customer_id_column="CUSTOMER_ID",
        tcv_column="TCV",
        acv_column="ACV",
    )


class FakeQueryClient:
    def __init__(self) -> None:
        self.calls = []

    def query(self, sql, parameters):
        self.calls.append((sql, parameters))
        if "CUSTOMER_POLICY" in sql:
            return [
                {
                    "customer_policy": "all_identified",
                    "customer_count": 100,
                    "total_tcv_usd": 300000,
                    "avg_tcv_per_customer_usd": 3000,
                    "total_acv_column_usd": 100000,
                    "avg_acv_column_per_customer_usd": 1000,
                    "total_one_year_value_usd": 100000,
                    "avg_one_year_value_per_customer_usd": 1000,
                    "customers_with_one_year_value": 100,
                    "one_year_value_customer_coverage_pct": 100,
                    "daily_proration_row_coverage_pct": 100,
                }
            ]
        return [
            {
                "rows_after_filters": 250,
                "identified_customers": 100,
                "confirmed_one_year_by_field_and_dates": 0,
                "duration_date_mismatch_rows": 3,
            }
        ]


class TermGrowthTests(unittest.TestCase):
    def test_no_behavior_assumption_returns_unavailable(self) -> None:
        client = FakeQueryClient()
        result = TermGrowthScenario(settings()).execute(
            client, {"fiscal_year": "2026"}, {"customer_policy": "all_identified"}
        )
        self.assertEqual(result["scenario_estimate"]["status"], "unavailable")
        self.assertEqual(result["selected_baseline"]["customer_count"], 100)
        self.assertEqual(len(client.calls), 2)
        self.assertNotIn("LIMIT", client.calls[0][0].upper())
        self.assertIn("%s", client.calls[0][0])
        self.assertEqual(client.calls[0][1][-1], "2026")

    def test_explicit_assumptions_are_labeled_and_calculated(self) -> None:
        result = TermGrowthScenario(settings()).execute(
            FakeQueryClient(),
            {},
            {
                "customer_policy": "all_identified",
                "customer_count_change_pct": 5,
                "customer_size_change_pct": -2,
            },
        )
        estimate = result["scenario_estimate"]
        self.assertEqual(estimate["status"], "assumption_based")
        self.assertAlmostEqual(estimate["number_of_customers"]["scenario_expected"], 105)
        self.assertAlmostEqual(estimate["customer_size"]["scenario_annualized_usd"], 980)
        self.assertAlmostEqual(
            estimate["combined_annualized_growth"]["change_pct"], 2.9
        )

    def test_unknown_customer_policy_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported customer policy"):
            TermGrowthScenario(settings()).execute(
                FakeQueryClient(), {}, {"customer_policy": "invented"}
            )


if __name__ == "__main__":
    unittest.main()
