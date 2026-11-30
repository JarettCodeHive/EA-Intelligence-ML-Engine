# Data and Formula Governance

## Provisional mappings

| Concept | Default mapping |
|---|---|
| Customer | `CAV_END_CUSTOMER_BU_ID` |
| TCV | `BOOKINGS_NET_PRICE_USD_AMT` |
| ACV | `ANNUALIZED_NET_PRICE_USD_AMT` |
| Duration | `DV_CONTRACT_DURATION`, assumed months |
| Term dates | `TERM_START_DATE`, `TERM_END_DATE` |
| Population | `EA_CATEGORY = Enterprise Agreement 3.0` and `SERVICE_FLG = N` |

All are configurable through environment variables, but configuration flexibility is not business approval.

## Current deterministic interpretation

`duration_value_normalization_v1` linearly normalizes committed value:

```text
target value = source value / source duration months * target duration months
```

This is a calculation assumption, not a behavioral prediction. It does not establish customer acquisition, conversion, renewal, churn, causal growth, or price elasticity.

## Behavioral outputs

Customer-count scenario values use an explicit assumption, a registry-approved fallback profile, or a future validated statistical/ML model. The current POC fallback uses a moderate `+5%` primary case and also presents `-5%`, `0%`, `+5%`, and `+10%` sensitivity cases. All fallback values are labelled `assumption_based`, are not historically validated, and require production ratification. The fallback can be disabled, in which case scenario customer count remains unavailable.

## Row-grain risk

The source may contain transaction, line, amendment, credit, cancellation or duplicate representations. Customer-level sums are not production-safe until the data owner approves row grain, deduplication key, transaction inclusion and status/action policies.
