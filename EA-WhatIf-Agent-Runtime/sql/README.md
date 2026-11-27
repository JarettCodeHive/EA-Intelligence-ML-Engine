# SQL Templates

These are aggregate templates, not raw extracts. Identifiers come only from validated configuration; user filter values are bound parameters.

- `term_growth_baseline.sql` returns three customer-policy aggregates.
- `term_growth_quality.sql` returns one data-quality summary.

Before production, use Snowflake query history and `EXPLAIN` on representative filters. If scans are repeatedly expensive, work with the data team on a deduplicated curated view/dynamic table and appropriate physical optimization. Do not add a row limit to make an incorrect full-extract design appear faster.
