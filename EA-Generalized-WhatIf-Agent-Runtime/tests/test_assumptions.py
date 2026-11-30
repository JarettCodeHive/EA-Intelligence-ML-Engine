from ea_generalized_whatif.assumptions import AssumptionResolver


def test_registry_default_resolves_moderate_case(registries, plan_12):
    values, context = AssumptionResolver(registries).resolve(
        plan_12, {}, use_registry_default=True
    )
    assert values == {"customer_count_change_pct": 5.0}
    assert context["source"] == "registry_default"
    assert context["selected_case_id"] == "moderate"
    assert [case["value"] for case in context["cases"]] == [-5.0, 0.0, 5.0, 10.0]


def test_default_can_be_disabled(registries, plan_12):
    values, context = AssumptionResolver(registries).resolve(
        plan_12, {}, use_registry_default=False
    )
    assert values == {}
    assert context["source"] == "none"


def test_explicit_assumption_takes_precedence(registries, plan_12):
    values, context = AssumptionResolver(registries).resolve(
        plan_12,
        {"customer_count_change_pct": 7},
        use_registry_default=True,
    )
    assert values == {"customer_count_change_pct": 7}
    assert context["source"] == "user_supplied"
