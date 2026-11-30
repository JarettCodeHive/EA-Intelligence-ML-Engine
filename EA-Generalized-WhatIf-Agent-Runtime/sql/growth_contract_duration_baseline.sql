WITH source_records AS (
    SELECT
        {customer_id_column} AS CUSTOMER_ID,
        TRY_TO_DOUBLE({tcv_column}::VARCHAR) AS TCV_USD,
        TRY_TO_DOUBLE({acv_column}::VARCHAR) AS ACV_USD,
        TRY_TO_DOUBLE({duration_column}::VARCHAR) AS DURATION_FIELD_MONTHS,
        {term_start_column} AS TERM_START_DATE,
        {term_end_column} AS TERM_END_DATE
    FROM {source_table}
    WHERE {category_column} = %s
      AND {service_flag_column} = %s
      {filter_clauses}
),
normalized_records AS (
    SELECT
        *,
        CASE
            WHEN TERM_START_DATE IS NOT NULL
             AND TERM_END_DATE IS NOT NULL
             AND TERM_END_DATE >= TERM_START_DATE
            THEN DATEDIFF('DAY', TERM_START_DATE, TERM_END_DATE) + 1
        END AS CONTRACT_DAYS,
        COALESCE(
            DURATION_FIELD_MONTHS,
            CASE
                WHEN TERM_START_DATE IS NOT NULL
                 AND TERM_END_DATE IS NOT NULL
                 AND TERM_END_DATE >= TERM_START_DATE
                THEN (DATEDIFF('DAY', TERM_START_DATE, TERM_END_DATE) + 1) / 30.4375
            END
        ) AS EFFECTIVE_DURATION_MONTHS
    FROM source_records
),
eligible_records AS (
    SELECT *
    FROM normalized_records
    WHERE CUSTOMER_ID IS NOT NULL
      AND TRIM(CUSTOMER_ID::VARCHAR) NOT IN ('', 'UNKNOWN', 'NULL', 'NONE')
      AND ABS(EFFECTIVE_DURATION_MONTHS - %s) <= %s
),
customer_totals AS (
    SELECT
        CUSTOMER_ID,
        SUM(COALESCE(TCV_USD, 0)) AS CUSTOMER_TCV_USD,
        SUM(COALESCE(ACV_USD, 0)) AS CUSTOMER_ACV_USD,
        COUNT(*) AS SOURCE_ROWS,
        COUNT(CONTRACT_DAYS) AS ROWS_WITH_VALID_TERM_DATES
    FROM eligible_records
    GROUP BY CUSTOMER_ID
),
policy_rows AS (
    SELECT 'all_identified' AS CUSTOMER_POLICY, *
    FROM customer_totals

    UNION ALL

    SELECT 'nonzero_tcv' AS CUSTOMER_POLICY, *
    FROM customer_totals
    WHERE ABS(CUSTOMER_TCV_USD) > 0.000000001

    UNION ALL

    SELECT 'positive_tcv' AS CUSTOMER_POLICY, *
    FROM customer_totals
    WHERE CUSTOMER_TCV_USD > 0.000000001
)
SELECT
    CUSTOMER_POLICY,
    COUNT(*) AS CUSTOMER_COUNT,
    SUM(CUSTOMER_TCV_USD) AS TOTAL_TCV_USD,
    AVG(CUSTOMER_TCV_USD) AS AVERAGE_TCV_PER_CUSTOMER_USD,
    SUM(CUSTOMER_ACV_USD) AS TOTAL_ACV_USD,
    AVG(CUSTOMER_ACV_USD) AS AVERAGE_ACV_PER_CUSTOMER_USD,
    SUM(SOURCE_ROWS) AS ELIGIBLE_SOURCE_ROWS,
    100.0 * SUM(ROWS_WITH_VALID_TERM_DATES) / NULLIF(SUM(SOURCE_ROWS), 0)
        AS VALID_TERM_DATE_ROW_COVERAGE_PCT
FROM policy_rows
GROUP BY CUSTOMER_POLICY
ORDER BY CASE CUSTOMER_POLICY
    WHEN 'all_identified' THEN 1
    WHEN 'nonzero_tcv' THEN 2
    WHEN 'positive_tcv' THEN 3
END
