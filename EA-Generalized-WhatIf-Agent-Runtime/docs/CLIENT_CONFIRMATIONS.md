# Client and Data-Owner Confirmations

The implementation is complete as a governed proof of concept. Production activation requires answers to these items:

1. Confirm the authoritative customer grain and customer identifier.
2. Confirm which field is TCV and whether bookings net price is additive at the selected row grain.
3. Confirm the ACV definition and reconciliation rule.
4. Confirm whether `DV_CONTRACT_DURATION` is measured in months and whether it or term dates are authoritative.
5. Confirm row deduplication and treatment of amendments, credits, cancellations, remove actions and transaction types.
6. Confirm unknown, null, zero-dollar and negative-dollar customer policies.
7. Confirm the EA 3.0 non-service population definition.
8. Approve the initial filter catalogue and value domains.
9. Assign metric, formula and capability owners and approval workflow.
10. Approve linear duration normalization and its business wording.
11. Decide which behavioral outputs may use explicit assumptions and which require validated models.
12. Confirm the Cortex Agent object, instructions, model, tools, role permissions and deployment authentication.
13. Ratify or replace the current customer-count sensitivity profile (`-5%`, `0%`, `+5%`, `+10%`) and its moderate default before production use.
14. Ratify the Monte Carlo triangular distribution, iteration count and reporting percentiles before production use.
