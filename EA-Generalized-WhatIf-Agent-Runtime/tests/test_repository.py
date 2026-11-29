from ea_generalized_whatif.data import GrowthDurationRepository


class FakeSession:
    def __init__(self):
        self.calls = []

    def query(self, sql, parameters):
        self.calls.append((sql, parameters))
        if "CUSTOMER_POLICY" in sql:
            return []
        return [{}]


def test_repository_binds_filters_and_durations(settings, registries, plan_24):
    plan_24["filters"] = {"fiscal_year": "2026", "region": "Americas"}
    session = FakeSession()
    result = GrowthDurationRepository(settings, registries).execute(session, plan_24)
    assert len(session.calls) == 2
    baseline_sql, baseline_parameters = session.calls[0]
    assert "FISCAL_YEAR = %s" in baseline_sql
    assert "REGION = %s" in baseline_sql
    assert "2026" not in baseline_sql
    assert baseline_parameters == [
        "Enterprise Agreement 3.0",
        "N",
        "2026",
        "Americas",
        36,
        1.0,
    ]
    assert session.calls[1][1][-4:] == [36, 1.0, 24, 1.0]
    assert result["query_provenance"]["read_only"] is True
