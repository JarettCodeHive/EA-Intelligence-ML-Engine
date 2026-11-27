import unittest

from ea_whatif.filters import compile_filters


class FilterTests(unittest.TestCase):
    def test_values_are_bound_and_not_interpolated(self) -> None:
        sql, parameters = compile_filters(
            {"fiscal_year": "2026", "region": "North America"}
        )
        self.assertEqual(sql, "AND FISCAL_YEAR = %s\n        AND REGION = %s")
        self.assertEqual(parameters, ["2026", "North America"])
        self.assertNotIn("2026", sql)

    def test_unknown_filter_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported filter"):
            compile_filters({"raw_sql": "1=1"})


if __name__ == "__main__":
    unittest.main()
