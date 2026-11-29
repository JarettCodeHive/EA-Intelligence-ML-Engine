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

Customer-count scenario values are unavailable unless supplied through an explicit assumption or a future validated statistical/ML model. Explicit percentage assumptions use `percentage_adjustment_v1` and are labelled `assumption_based`.

## Row-grain risk

The source may contain transaction, line, amendment, credit, cancellation or duplicate representations. Customer-level sums are not production-safe until the data owner approves row grain, deduplication key, transaction inclusion and status/action policies.
