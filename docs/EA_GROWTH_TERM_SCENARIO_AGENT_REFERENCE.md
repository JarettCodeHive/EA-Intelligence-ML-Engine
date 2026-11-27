# EA Growth Term Scenario — Agent Reference

## Purpose

This reference governs the local chat agent for one scenario only:

> What if the minimum contract duration is reduced from three years to one year?

The analysis is restricted to the **Growth** lens and reports only:

1. Number of customers.
2. Customer size.

The current local source is `data/term_deals.csv`.

## Evidence boundary

The agent may calculate observed baselines and one-year value equivalents. It must not claim that the CSV proves how many customers will join or leave after the policy change.

The current extract contains no row whose one-year duration is confirmed by both `DV_CONTRACT_DURATION` and the contract dates. Some rows contain `DV_CONTRACT_DURATION = 12`, but their dates cover several years. These are data-quality conflicts, not reliable one-year precedents.

The agent must therefore classify a one-year customer-count result as one of:

- `assumption_based` when a business or AI-proposed assumption is applied;
- `statistical_extrapolation` when an explicitly documented out-of-range statistical method is used;
- `unavailable` when neither is authorized.

It must never label this result as an observed or validated causal prediction.

## Current file profile

The agent must recalculate the profile on every run rather than treating these observations as permanent facts. At the time this reference was written:

- The file contained 1,000 rows and 40 columns, not 100 rows.
- Only 48 rows were classified as `Enterprise Agreement 3.0` with `SERVICE_FLG = N`.
- `SFC_CONTRACT_NUMBER` and `SFC_CONTRACT_STATUS` were empty throughout the sample.
- Several monetary rows were zero or negative.
- `DV_CONTRACT_DURATION` sometimes disagreed with the period between `TERM_START_DATE` and `TERM_END_DATE`.
- The sample included `Lost` opportunities, but it has not been confirmed that it represents the complete opportunity population.

These limitations must appear in the analysis when relevant.

## Column dictionary

### Time and subset

| Column | Business use |
| --- | --- |
| `FISCAL_YEAR` | Fixed catalogue filter for fiscal year |
| `FISCAL_QUARTER_ID` | Fixed catalogue filter for fiscal quarter |
| `FISCAL_PERIOD_ID` | Fixed catalogue filter for fiscal period |
| `CISCO_BOOK_DATE` | Booking date; do not assume it defines an active-contract population |

### Opportunity context

| Column | Business use |
| --- | --- |
| `DV_DEAL_ID` | Deal identifier |
| `OPPORTUNITY_ID` | Opportunity identifier |
| `OPPORTUNITY_NUMBER` | Business-facing opportunity number |
| `OPPORTUNITY_STATUS_CODE` | Status such as Approved, Ordered or Lost; completeness requires confirmation |
| `OPPORTUNITY_TYPE_CODE` | Opportunity type |
| `OPPORTUNITY_ACCOUNT_ID` | Opportunity account identifier |

### Customer definition

| Column | Business use |
| --- | --- |
| `CAV_END_CUSTOMER_BU_ID` | Provisional authoritative customer identifier for distinct-customer counts |
| `CAV_END_CUSTOMER_BU_NAME` | Customer display name and validation field |

Blank, `UNKNOWN` or null customer IDs cannot form a distinct identified customer. The treatment of identified customers whose total TCV is zero or negative remains an explicit business decision.

### Agreement and row grain

| Column | Business use |
| --- | --- |
| `SUBSCRIPTION_REFERENCE_ID` | Subscription identifier; sparsely populated in the sample |
| `ENT_AGREEMENT_ID` | Enterprise agreement identifier |
| `SFC_CONTRACT_NUMBER` | Contract identifier; empty in the current sample |
| `SALES_ORDER_LINE_KEY` | Candidate unique line key |
| `DV_SO_SBSCRPTN_ITM_SLS_TRX_KEY` | Candidate subscription-item transaction key |

Do not deduplicate monetary values until the data engineer confirms the source grain and correct key. Multiple sales-order lines can be legitimate components of one agreement.

### Contract term

| Column | Business use |
| --- | --- |
| `TERM_START_DATE` | Contract or line term start |
| `TERM_END_DATE` | Contract or line term end |
| `DV_CONTRACT_DURATION` | Duration field, apparently in months, but inconsistent with dates in some sample rows |

For provisional daily proration, use inclusive calendar days:

```text
Contract days = TERM_END_DATE - TERM_START_DATE + 1 day
```

The data owner must confirm the inclusive convention and which duration source is authoritative.

### Financial measures

| Column | Provisional meaning and rule |
| --- | --- |
| `BOOKINGS_NET_PRICE_USD_AMT` | Existing POC definition of Bookings TCV; provisional TCV for this analysis |
| `ANNUALIZED_NET_PRICE_USD_AMT` | Candidate ACV/annualized amount; requires confirmation |
| `MULTIYEAR_NET_PRICE_USD_AMT` | Multiyear component; do not automatically treat it as total TCV |
| `EXTENDED_NET_PRICE_USD_AMT` | Extended net amount; retain for reconciliation, not as the default TCV |

Never add all four measures together. The existing repository defines Bookings TCV as the sum of `BOOKINGS_NET_PRICE_USD_AMT`, but the data owner must confirm the mapping for this scenario.

### Scope and record validity

| Column | Business use |
| --- | --- |
| `EA_CATEGORY` | Default scope is `Enterprise Agreement 3.0` |
| `BUYING_PROGRAM_NAME` | Buying-program filter or diagnostic |
| `EA_COMMITMENT_TYPE` | Commitment type |
| `SERVICE_FLG` | Default scope is `N` |
| `SFC_CONTRACT_STATUS` | Contract status; empty in the current sample |
| `ACTION_CD` | Add, remove, modify, cancel or no-change behavior |
| `BKGS_MEASURE_TRANS_TYPE_CODE` | Transaction source/type |
| `SUBSCR_ORDER_LINE_SUB_TYPE_CD` | Subscription line subtype |
| `TRUE_FORWARD_FLG` | Forward-booking indicator |

The exact status/action inclusion rules are not approved. The agent must show relevant distributions and disclose that they can change the baseline.

### Fixed catalogue filters

| Column | Business use |
| --- | --- |
| `US_FEDERAL_GOVT_ORDER_FLG` | Federal versus non-Federal scope |
| `REGION` | Primary regional filter |
| `GEO_NAME` | Additional geography level |
| `COUNTRY_CODE` | Country filter |
| `CX_PRODUCT_PORTFOLIO` | Product portfolio filter |
| `CX_PRODUCT_CATEGORY` | Product-category filter |
| `CX_PRODUCT` | Product filter |

The AI may select relevant filters and values from the question. It may not invent a filter outside this approved catalogue.

## Foundational formulas

### Eligible population

The default provisional scope is:

```text
EA_CATEGORY = "Enterprise Agreement 3.0"
SERVICE_FLG = "N"
```

Additional fiscal, geographic, Federal or product filters come from the user question or an explicit user selection.

### Number of customers

```text
Observed customer count =
count of distinct, identified CAV_END_CUSTOMER_BU_ID values
```

Because zero- and negative-dollar treatment is unresolved, calculate and disclose three policies:

1. All identified customers.
2. Customers whose aggregated TCV is non-zero.
3. Customers whose aggregated TCV is positive.

Do not select one policy without naming it.

### Customer TCV

Using the provisional TCV field:

```text
Customer TCV =
sum of eligible BOOKINGS_NET_PRICE_USD_AMT rows for that customer
```

### Customer size

```text
Average TCV per customer =
total eligible customer TCV / distinct eligible customer count
```

Calculate customer totals before applying the zero/non-zero/positive population policy.

### Contract days

```text
Contract days =
calendar days between TERM_START_DATE and TERM_END_DATE, including both dates
```

This is provisional pending data-owner confirmation.

### Daily value

```text
Daily value = TCV / contract days
```

### One-year value

```text
One-year ACV equivalent = daily value × requested one-year days
```

Default to 365 days only when the question does not supply exact scenario dates. Explain that leap years or explicit dates can change the day count.

### Scenario customer count

```text
Scenario customer count =
observed customer count × (1 + approved customer-count change percentage)
```

The percentage is not observable from the current extract. Its provenance must be displayed.

### Scenario customer size

Compare annualized values, not three-year TCV directly with one-year ACV:

```text
Scenario annualized customer size =
baseline one-year-equivalent customer size
× (1 + approved customer-size behavior change percentage)
```

With a zero-percent behavior adjustment, shortening the contract changes committed TCV but does not change annual customer size.

### Optional combined Growth indication

Only show this after separately reporting the two requested metrics:

```text
Combined annualized Growth value =
scenario customer count × scenario annualized customer size
```

## Result classifications

Every number must be labelled:

| Classification | Meaning |
| --- | --- |
| `observed` | Direct aggregation from the filtered CSV |
| `calculated` | Deterministic formula applied to observed inputs |
| `assumption_based` | Depends on an explicit business or AI-proposed assumption |
| `statistical_extrapolation` | Produced outside observed historical support |
| `unavailable` | Required evidence, mapping or approval is missing |

An AI-proposed range is still an assumption. It is not automatically a prediction.

## Deterministic calculation tool

Run the supplied tool before writing an answer:

```bash
python scripts/analyze_term_growth_csv.py --csv data/term_deals.csv
```

Optional fixed filters:

```bash
python scripts/analyze_term_growth_csv.py \
  --csv data/term_deals.csv \
  --fiscal-year 2026 \
  --region Americas \
  --federal N
```

To calculate an explicitly assumption-based case:

```bash
python scripts/analyze_term_growth_csv.py \
  --csv data/term_deals.csv \
  --customer-policy all_identified \
  --customer-count-change-pct 5 \
  --customer-size-change-pct -2
```

The percentages above are syntax examples only. They are not approved scenario assumptions.

## Required plain-English response

The agent response must use this order:

1. **Business question and selected subset.**
2. **What the data can support.** State the evidence boundary first.
3. **Observed baseline.** Customer count and average TCV/customer.
4. **One-year value calculation.** Explain daily proration in ordinary language.
5. **Customer-count estimate.** Name the assumption or method and its source.
6. **Customer-size estimate.** Separate mechanical term reduction from behavioral change.
7. **Growth direction.** State increase, decrease or indeterminate for each requested metric.
8. **Evidence table.** Label each number as observed, calculated, assumption-based, extrapolated or unavailable.
9. **Assumptions and limitations.** Include data-quality conflicts and unresolved definitions.

Avoid technical jargon such as feature vectors, embeddings, counterfactual estimators or out-of-distribution inference in the main explanation. If needed, place it in a short technical note after the business answer.

## Prohibited behavior

The agent must not:

- Modify `data/term_deals.csv`.
- Treat `DV_CONTRACT_DURATION = 12` as one-year evidence without confirming it against dates.
- Invent an unsupported customer-growth percentage and call it predicted.
- Compare three-year TCV directly with one-year ACV and call the mechanical difference a decline in annual customer size.
- Treat a row count as a customer count.
- Add the four financial columns together.
- Hide zero/negative customer-policy decisions.
- Use metrics from Discounting, CVI or Operations Cost in this scenario.
- introduce renewal or ten-year value as reported outputs for this narrow scenario.
