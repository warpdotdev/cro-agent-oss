-- =============================================================================
-- CRO Agent 3: Experiment Monitoring Query Templates
-- Parameterized with {{EXPERIMENT_ID}}, {{DAYS}}
-- AB properties are in your-gcp-project.events.pages (nested_properties JSON)
-- Conversions are in your-gcp-project.analytics.website_conversion (joined by anonymous_id + date)
-- =============================================================================

-- M1: Experiment enrollment and conversion by variant
-- Use: Primary monitoring query — shows enrollment, conversion rate per variant
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') AS experiment_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    MIN(timestamp) AS first_seen,
    DATE(MIN(timestamp)) AS first_seen_date
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {{DAYS}} DAY)
  GROUP BY anonymous_id, experiment_id, variant_id
),
conversions AS (
  SELECT
    anonymous_id,
    pageview_date,
    LOGICAL_OR(did_download_same_day) AS did_download_same_day,
    LOGICAL_OR(did_on_page_download_cta_click) AS did_on_page_download_cta_click,
    LOGICAL_OR(did_signup_same_day) AS did_signup_same_day
  FROM `your-gcp-project.analytics.website_conversion`
  GROUP BY anonymous_id, pageview_date
)
SELECT
  a.variant_id,
  COUNT(DISTINCT a.anonymous_id) AS enrolled_visitors,
  COUNTIF(c.did_download_same_day = TRUE) AS downloads,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_download_same_day = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS download_cvr_pct,
  COUNTIF(c.did_on_page_download_cta_click = TRUE) AS cta_clicks,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_on_page_download_cta_click = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS cta_click_rate_pct,
  COUNTIF(c.did_signup_same_day = TRUE) AS signups,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_signup_same_day = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS signup_rate_pct
FROM ab_assignments a
LEFT JOIN conversions c
  ON a.anonymous_id = c.anonymous_id
  AND c.pageview_date = a.first_seen_date
GROUP BY a.variant_id
ORDER BY a.variant_id;

-- M2: Daily enrollment trend by variant
-- Use: Verify split is correct, spot anomalies in enrollment volume
SELECT
  DATE(timestamp) AS day,
  JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
  COUNT(DISTINCT anonymous_id) AS new_visitors
FROM `your-gcp-project.events.pages`
WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
  AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {{DAYS}} DAY)
GROUP BY day, variant_id
ORDER BY day DESC, variant_id;

-- M3: Conversion by variant segmented by paid vs organic (directional only)
-- Use: Check if paid and organic move in the same direction
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    DATE(MIN(timestamp)) AS first_seen_date
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {{DAYS}} DAY)
  GROUP BY anonymous_id, variant_id
),
conversions AS (
  SELECT
    anonymous_id,
    pageview_date,
    LOGICAL_OR(is_paid) AS is_paid,
    LOGICAL_OR(did_download_same_day) AS did_download_same_day
  FROM `your-gcp-project.analytics.website_conversion`
  GROUP BY anonymous_id, pageview_date
)
SELECT
  a.variant_id,
  c.is_paid,
  COUNT(DISTINCT a.anonymous_id) AS visitors,
  COUNTIF(c.did_download_same_day = TRUE) AS downloads,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_download_same_day = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS download_cvr_pct
FROM ab_assignments a
LEFT JOIN conversions c
  ON a.anonymous_id = c.anonymous_id
  AND c.pageview_date = a.first_seen_date
GROUP BY a.variant_id, c.is_paid
ORDER BY a.variant_id, c.is_paid DESC;

-- V1: Validation phase — enrollment split and health check (first ~3 hours)
-- Use: Verify the experiment is routing correctly during the validation phase
WITH totals AS (
  SELECT
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    COUNT(DISTINCT anonymous_id) AS visitors,
    MIN(timestamp) AS first_assignment,
    MAX(timestamp) AS latest_assignment
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
  GROUP BY variant_id
)
SELECT
  variant_id,
  visitors,
  ROUND(visitors * 100.0 / SUM(visitors) OVER (), 2) AS pct_of_total,
  first_assignment,
  latest_assignment,
  TIMESTAMP_DIFF(latest_assignment, first_assignment, MINUTE) AS active_minutes
FROM totals
ORDER BY variant_id;

-- M4: Check for active experiments on a specific page path
-- Use: Verify only one experiment is live per page before starting a new one
SELECT
  JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') AS experiment_id,
  JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
  COUNT(DISTINCT anonymous_id) AS visitors_last_24h
FROM `your-gcp-project.events.pages`
WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.path') = '{{LP_PATH}}'
  AND JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') IS NOT NULL
  AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
GROUP BY experiment_id, variant_id
ORDER BY visitors_last_24h DESC;
