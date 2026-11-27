# Term Duration Growth Scenario

## Question

What if the minimum contract duration is reduced from three years to one year?

Current scope is Growth only, using number of customers and customer size.

## Baseline

The query restricts the source population to EA 3.0, non-service rows and any approved user filters. It groups rows by the configured customer identifier and reports three policies:

1. All identified customers.
2. Customers whose aggregated TCV is non-zero.
3. Customers whose aggregated TCV is positive.

Current customer count is the number of eligible customer groups. Current customer size is total eligible TCV divided by that count.

## One-year normalization

For records with valid term dates:

`one-year value = TCV / inclusive contract days × target days`

The default target is 365 days. This is a mechanical value normalization, not evidence that customers will buy, renew or spend differently under a one-year minimum.

## Behavioral change

Customer-count and customer-size changes remain unavailable unless the caller supplies approved assumptions or a later validated statistical/ML model provides them. Explicit assumptions are labeled `assumption_based`; they must never be called predictions.

When supplied:

- Scenario customers = baseline customers × (1 + customer-count change percent).
- Scenario annual customer size = normalized annual size × (1 + customer-size change percent).
- Combined annualized indication is displayed only after the two requested metrics.

## Quality checks

The second aggregate query counts duration/date disagreements, one-year and three-year evidence, blank statuses, remove/cancel actions, and zero/negative TCV rows. These warnings remain visible in the result contract and explanation.
