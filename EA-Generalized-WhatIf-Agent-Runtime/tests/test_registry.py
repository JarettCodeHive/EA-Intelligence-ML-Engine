from ea_generalized_whatif.calculation import FormulaEngine


def test_all_registries_load_and_cross_validate(registries):
    assert len(registries.all("metrics")) == 2
    assert len(registries.all("levers")) == 1
    assert len(registries.all("formulas")) == 2
    assert len(registries.all("assumptions")) == 1
    assert len(registries.all("simulations")) == 1
    assert len(registries.fingerprint) == 64
    FormulaEngine(registries)


def test_planning_catalog_excludes_sql_and_expressions(registries):
    catalogue = registries.planning_catalog()
    assert "expression" not in str(catalogue)
    assert "baseline_sql" not in str(catalogue)
    assert catalogue["assumption_profiles"][0]["default_case_id"] == "moderate"
    assert catalogue["simulation_profiles"][0]["distribution_type"] == "triangular"
