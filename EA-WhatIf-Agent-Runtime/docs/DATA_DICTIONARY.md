# Provisional Data Dictionary

These mappings must be confirmed by the data engineer before production use.

| Business concept | Default Snowflake column | Use |
|---|---|---|
| Customer | `CAV_END_CUSTOMER_BU_ID` | Distinct customer and customer-level aggregation |
| Customer name | `CAV_END_CUSTOMER_BU_NAME` | Display only; not required by aggregate query |
| TCV | `BOOKINGS_NET_PRICE_USD_AMT` | Provisional contract value input |
| ACV | `ANNUALIZED_NET_PRICE_USD_AMT` | Comparison with calculated annual value |
| Term start/end | `TERM_START_DATE`, `TERM_END_DATE` | Inclusive day count and annualization |
| Duration | `DV_CONTRACT_DURATION` | Historical-duration quality check; assumed months |
| EA population | `EA_CATEGORY` | Defaults to `Enterprise Agreement 3.0` |
| Service exclusion | `SERVICE_FLG` | Defaults to `N` |
| Status/action | `OPPORTUNITY_STATUS_CODE`, `ACTION_CD` | Quality checks pending approved inclusion rules |

## Required confirmations

- Correct customer grain: CAV/BU, account, agreement or another entity.
- Correct additive TCV measure and handling of credits, cancellations and amendments.
- Whether annualized net price is the approved ACV definition.
- Whether term dates are inclusive and which duration field is authoritative.
- Deduplication key for finance rows and treatment of transaction types.
- Approved status/action filters and zero, negative, unknown or null-customer policy.
- Fiscal, geography and product values that may be exposed as filters.
