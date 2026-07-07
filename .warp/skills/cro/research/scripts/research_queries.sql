-- =============================================================================
-- CRO Agent 1: Research Query Templates
-- All queries are parameterized with {{CAMPAIGN_ID}}, {{LP_PATH}}, {{DAYS}}
-- =============================================================================

-- =============================================================================
-- CAMPAIGN DISCOVERY
-- =============================================================================

-- A0: Find campaigns driving paid traffic to an LP (via gclid join)
-- Use: Discover which campaigns to analyze for a given LP. Run this first.
WITH campaign_clicks AS (
  SELECT
    cs.campaign_id,
    COUNT(DISTINCT cwc.gclid) AS clicks_to_lp,
    COUNT(DISTINCT CASE WHEN cwc.did_download_same_day THEN cwc.gclid END) AS downloads
  FROM `your-gcp-project.analytics.website_conversion` cwc
  JOIN `your-gcp-project.google_ads.ads_ClickStats_ADS_CUSTOMER_ID` cs
    ON cwc.gclid = cs.click_view_gclid
  WHERE cwc.path = '{{LP_PATH}}'
    AND cwc.pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
    AND cwc.gclid IS NOT NULL
  GROUP BY cs.campaign_id
  HAVING clicks_to_lp >= 5
),
campaign_names AS (
  SELECT campaign_id, campaign_name, campaign_status,
    ROW_NUMBER() OVER (PARTITION BY campaign_id ORDER BY _PARTITIONTIME DESC) AS rn
  FROM `your-gcp-project.google_ads.p_ads_Campaign_ADS_CUSTOMER_ID`
)
SELECT
  cc.campaign_id,
  cn.campaign_name,
  cn.campaign_status,
  cc.clicks_to_lp,
  cc.downloads,
  ROUND(SAFE_DIVIDE(cc.downloads, cc.clicks_to_lp) * 100, 2) AS lp_cvr_pct
FROM campaign_clicks cc
JOIN campaign_names cn ON cc.campaign_id = cn.campaign_id AND cn.rn = 1
ORDER BY cc.clicks_to_lp DESC;

-- =============================================================================
-- SOURCE A: Campaign & Keyword Performance
-- =============================================================================

-- A1: Campaign daily performance (trend data)
-- Use: Identify performance trends, spot degradation or improvement
SELECT
  segments_date,
  SUM(metrics_clicks) AS clicks,
  SUM(metrics_impressions) AS impressions,
  ROUND(SAFE_DIVIDE(SUM(metrics_clicks), SUM(metrics_impressions)) * 100, 2) AS ctr_pct,
  ROUND(SUM(metrics_cost_micros) / 1e6, 2) AS spend_usd,
  ROUND(SAFE_DIVIDE(SUM(metrics_cost_micros) / 1e6, SUM(metrics_clicks)), 2) AS cpc_usd,
  SUM(CAST(metrics_conversions AS INT64)) AS conversions,
  ROUND(SAFE_DIVIDE(SUM(CAST(metrics_conversions AS INT64)), SUM(metrics_clicks)) * 100, 2) AS cvr_pct
FROM `your-gcp-project.google_ads.ads_CampaignBasicStats_ADS_CUSTOMER_ID`
WHERE campaign_id = {{CAMPAIGN_ID}}
  AND segments_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY segments_date
ORDER BY segments_date DESC;

-- A2: Keyword performance (what bid keywords are performing best/worst)
-- Use: Identify high-volume/low-CVR keywords (messaging gap) and high-CVR keywords (what resonates)
SELECT
  k.ad_group_criterion_keyword_text AS keyword,
  k.ad_group_criterion_keyword_match_type AS match_type,
  SUM(ks.metrics_clicks) AS clicks,
  SUM(ks.metrics_impressions) AS impressions,
  ROUND(SAFE_DIVIDE(SUM(ks.metrics_clicks), SUM(ks.metrics_impressions)) * 100, 2) AS ctr_pct,
  ROUND(SUM(ks.metrics_cost_micros) / 1e6, 2) AS spend_usd,
  ROUND(SAFE_DIVIDE(SUM(ks.metrics_cost_micros) / 1e6, SUM(ks.metrics_clicks)), 2) AS cpc_usd,
  SUM(CAST(ks.metrics_conversions AS INT64)) AS conversions,
  ROUND(SAFE_DIVIDE(SUM(CAST(ks.metrics_conversions AS INT64)), SUM(ks.metrics_clicks)) * 100, 2) AS cvr_pct
FROM `your-gcp-project.google_ads.ads_KeywordBasicStats_ADS_CUSTOMER_ID` ks
JOIN `your-gcp-project.google_ads.ads_Keyword_ADS_CUSTOMER_ID` k
  ON ks.ad_group_criterion_criterion_id = k.ad_group_criterion_criterion_id
  AND ks.campaign_id = k.campaign_id
WHERE ks.campaign_id = {{CAMPAIGN_ID}}
  AND ks.segments_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY keyword, match_type
ORDER BY clicks DESC
LIMIT 25;

-- A3: Actual search queries (what users literally typed)
-- Use: Understand user intent — these are the actual phrases users searched
SELECT
  search_term_view_search_term AS search_query,
  SUM(metrics_clicks) AS clicks,
  SUM(metrics_impressions) AS impressions,
  ROUND(SAFE_DIVIDE(SUM(metrics_clicks), SUM(metrics_impressions)) * 100, 2) AS ctr_pct,
  ROUND(SUM(metrics_cost_micros) / 1e6, 2) AS spend_usd,
  SUM(CAST(metrics_conversions AS INT64)) AS conversions,
  ROUND(SAFE_DIVIDE(SUM(CAST(metrics_conversions AS INT64)), SUM(metrics_clicks)) * 100, 2) AS cvr_pct
FROM `your-gcp-project.google_ads.ads_SearchQueryStats_ADS_CUSTOMER_ID`
WHERE campaign_id = {{CAMPAIGN_ID}}
  AND segments_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY search_query
ORDER BY clicks DESC
LIMIT 25;


-- =============================================================================
-- SOURCE F: Our Ad Copy vs LP Copy
-- =============================================================================

-- F1: Our responsive search ad headlines and descriptions for this campaign
-- Use: Compare ad messaging to LP copy. If ad leads with "AI" but LP doesn't, that's a gap.
-- The assetPerformanceLabel field shows which headlines Google rates as BEST/GOOD/LEARNING/PENDING.
SELECT
  ad_group_ad_ad_responsive_search_ad_headlines AS headlines_json,
  ad_group_ad_ad_responsive_search_ad_descriptions AS descriptions_json,
  ad_group_ad_ad_final_urls AS final_urls,
  ad_group_ad_status
FROM `your-gcp-project.google_ads.ads_Ad_ADS_CUSTOMER_ID`
WHERE campaign_id = {{CAMPAIGN_ID}}
  AND ad_group_ad_ad_type = 'RESPONSIVE_SEARCH_AD'
  AND ad_group_ad_status = 'ENABLED'
LIMIT 10;


-- =============================================================================
-- SOURCE B: On-Page Behavior
-- =============================================================================

-- B1: Overall conversion funnel for the LP
-- Use: Baseline metrics — pageviews, CTA click rate, download rate
SELECT
  COUNT(*) AS total_pageviews,
  COUNT(DISTINCT anonymous_id) AS unique_visitors,
  COUNTIF(is_paid = TRUE) AS paid_pageviews,
  COUNTIF(is_paid = FALSE) AS organic_pageviews,
  COUNTIF(did_any_on_page_cta_click = TRUE) AS cta_clicks,
  ROUND(SAFE_DIVIDE(COUNTIF(did_any_on_page_cta_click = TRUE), COUNT(*)) * 100, 2) AS cta_click_rate_pct,
  COUNTIF(did_on_page_download_cta_click = TRUE) AS download_cta_clicks,
  ROUND(SAFE_DIVIDE(COUNTIF(did_on_page_download_cta_click = TRUE), COUNT(*)) * 100, 2) AS download_click_rate_pct,
  COUNTIF(did_download_same_day = TRUE) AS downloads_same_day,
  ROUND(SAFE_DIVIDE(COUNTIF(did_download_same_day = TRUE), COUNT(*)) * 100, 2) AS download_cvr_pct,
  COUNTIF(did_signup_same_day = TRUE) AS signups_same_day
FROM `your-gcp-project.analytics.website_conversion`
WHERE path = '{{LP_PATH}}'
  AND pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY);

-- B2: Paid vs organic conversion comparison
-- Use: Understand if paid traffic converts differently than organic
SELECT
  is_paid,
  COUNT(*) AS pageviews,
  COUNTIF(did_any_on_page_cta_click = TRUE) AS cta_clicks,
  ROUND(SAFE_DIVIDE(COUNTIF(did_any_on_page_cta_click = TRUE), COUNT(*)) * 100, 2) AS cta_rate_pct,
  COUNTIF(did_on_page_download_cta_click = TRUE) AS dl_clicks,
  ROUND(SAFE_DIVIDE(COUNTIF(did_on_page_download_cta_click = TRUE), COUNT(*)) * 100, 2) AS dl_rate_pct,
  COUNTIF(did_download_same_day = TRUE) AS downloads,
  ROUND(SAFE_DIVIDE(COUNTIF(did_download_same_day = TRUE), COUNT(*)) * 100, 2) AS dl_cvr_pct
FROM `your-gcp-project.analytics.website_conversion`
WHERE path = '{{LP_PATH}}'
  AND pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY is_paid
ORDER BY is_paid DESC;

-- B3: OS and device breakdown
-- Use: See which OS/device segments convert best/worst
SELECT
  os_category,
  device,
  COUNT(*) AS pageviews,
  ROUND(SAFE_DIVIDE(COUNTIF(did_on_page_download_cta_click = TRUE), COUNT(*)) * 100, 2) AS dl_click_rate_pct,
  ROUND(SAFE_DIVIDE(COUNTIF(did_download_same_day = TRUE), COUNT(*)) * 100, 2) AS dl_cvr_pct
FROM `your-gcp-project.analytics.website_conversion`
WHERE path = '{{LP_PATH}}'
  AND pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY os_category, device
ORDER BY pageviews DESC;

-- B4: CTA clicks by location and type
-- Use: Understand which CTAs on the page are most clicked (hero vs header vs nav)
SELECT
  on_page_cta_type,
  on_page_cta_click_loc,
  on_page_cta_download_os_category,
  on_page_cta_download_package,
  COUNT(*) AS clicks
FROM `your-gcp-project.analytics.website_conversion`
WHERE path = '{{LP_PATH}}'
  AND pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
  AND did_any_on_page_cta_click = TRUE
GROUP BY on_page_cta_type, on_page_cta_click_loc, on_page_cta_download_os_category, on_page_cta_download_package
ORDER BY clicks DESC;

-- B5: LP benchmark vs other paid search LPs
-- Use: Compare this LP's conversion rate to others
SELECT
  path,
  COUNT(*) AS pageviews,
  ROUND(SAFE_DIVIDE(COUNTIF(did_on_page_download_cta_click = TRUE), COUNT(*)) * 100, 2) AS dl_click_rate_pct,
  ROUND(SAFE_DIVIDE(COUNTIF(did_download_same_day = TRUE), COUNT(*)) * 100, 2) AS dl_cvr_pct
FROM `your-gcp-project.analytics.website_conversion`
WHERE is_paid = TRUE
  AND channel = 'search'
  AND pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY path
HAVING pageviews >= 50
ORDER BY pageviews DESC
LIMIT 20;

-- B6: Path analysis — where do visitors go after the LP?
-- Use: Understand exit behavior, identify if visitors are dropping off or continuing to download
SELECT
  next_pageview_path,
  next_pageview_property,
  COUNT(*) AS visitors,
  ROUND(SAFE_DIVIDE(COUNT(*), SUM(COUNT(*)) OVER()) * 100, 2) AS pct_of_total
FROM `your-gcp-project.analytics.attributed_page_events`
WHERE path = '{{LP_PATH}}'
  AND event_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
  AND next_pageview_path IS NOT NULL
GROUP BY next_pageview_path, next_pageview_property
ORDER BY visitors DESC
LIMIT 15;

-- B7: Country breakdown for paid traffic
-- Use: See which geos convert best/worst on this LP
SELECT
  geo_country,
  COUNT(*) AS pageviews,
  ROUND(SAFE_DIVIDE(COUNTIF(did_on_page_download_cta_click = TRUE), COUNT(*)) * 100, 2) AS dl_click_rate_pct,
  ROUND(SAFE_DIVIDE(COUNTIF(did_download_same_day = TRUE), COUNT(*)) * 100, 2) AS dl_cvr_pct
FROM `your-gcp-project.analytics.website_conversion`
WHERE path = '{{LP_PATH}}'
  AND is_paid = TRUE
  AND pageview_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY geo_country
ORDER BY pageviews DESC
LIMIT 15;


-- =============================================================================
-- EXPERIMENT MONITORING (Agent 3)
-- =============================================================================
-- These queries use RudderStack raw page events to get AB variant assignments.
-- The AB framework sends ab_experiment_id and ab_variant_id as page view properties.
-- We join to website_conversion on anonymous_id + date for conversion data.

-- E1: Experiment enrollment and conversion by variant (primary monitoring query)
-- Use: Get enrollment counts, conversion rates per variant, for experiment health + significance
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') AS experiment_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    MIN(timestamp) AS first_seen
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
    AND timestamp >= TIMESTAMP('{{START_DATE}}')
  GROUP BY anonymous_id, experiment_id, variant_id
)
SELECT
  a.variant_id,
  COUNT(DISTINCT a.anonymous_id) AS enrolled,
  COUNT(DISTINCT CASE WHEN c.did_download_same_day THEN a.anonymous_id END) AS downloads,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN c.did_download_same_day THEN a.anonymous_id END),
    COUNT(DISTINCT a.anonymous_id)
  ) * 100, 2) AS download_cvr_pct,
  COUNT(DISTINCT CASE WHEN c.did_on_page_download_cta_click THEN a.anonymous_id END) AS cta_clicks,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN c.did_on_page_download_cta_click THEN a.anonymous_id END),
    COUNT(DISTINCT a.anonymous_id)
  ) * 100, 2) AS cta_click_rate_pct
FROM ab_assignments a
LEFT JOIN `your-gcp-project.analytics.website_conversion` c
  ON a.anonymous_id = c.anonymous_id
  AND c.path = '{{LP_PATH}}'
  AND c.pageview_date >= DATE('{{START_DATE}}')
GROUP BY a.variant_id
ORDER BY a.variant_id;

-- E2: Daily enrollment trend by variant
-- Use: Verify traffic split is stable over time, catch implementation issues
WITH ab_daily AS (
  SELECT
    DATE(timestamp) AS day,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    COUNT(DISTINCT anonymous_id) AS visitors
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
    AND timestamp >= TIMESTAMP('{{START_DATE}}')
  GROUP BY anonymous_id, variant_id
)
SELECT
  day,
  variant_id,
  visitors,
  ROUND(SAFE_DIVIDE(visitors, SUM(visitors) OVER (PARTITION BY day)) * 100, 1) AS pct_of_day
FROM ab_daily
ORDER BY day DESC, variant_id;

-- E3: Experiment results by paid vs organic (directional monitoring)
-- Use: Check if paid and organic traffic respond differently to the variant
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    MIN(timestamp) AS first_seen
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{{EXPERIMENT_ID}}'
    AND timestamp >= TIMESTAMP('{{START_DATE}}')
  GROUP BY anonymous_id, variant_id
)
SELECT
  a.variant_id,
  c.is_paid,
  COUNT(DISTINCT a.anonymous_id) AS enrolled,
  COUNT(DISTINCT CASE WHEN c.did_download_same_day THEN a.anonymous_id END) AS downloads,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN c.did_download_same_day THEN a.anonymous_id END),
    COUNT(DISTINCT a.anonymous_id)
  ) * 100, 2) AS download_cvr_pct
FROM ab_assignments a
LEFT JOIN `your-gcp-project.analytics.website_conversion` c
  ON a.anonymous_id = c.anonymous_id
  AND c.path = '{{LP_PATH}}'
  AND c.pageview_date >= DATE('{{START_DATE}}')
GROUP BY a.variant_id, c.is_paid
ORDER BY a.variant_id, c.is_paid DESC;


-- =============================================================================
-- SOURCE D: Organic Search (Google Search Console)
-- =============================================================================

-- D1: Organic search queries driving traffic to this LP (or related URLs)
-- Use: Understand organic intent, compare to paid keywords, find messaging gaps
-- NOTE: The organic URL may differ from the paid LP URL (e.g. /example-page vs /example-landing-page)
-- Search for URLs containing the LP slug or related terms
SELECT
  query,
  url,
  SUM(clicks) AS clicks,
  SUM(impressions) AS impressions,
  ROUND(SAFE_DIVIDE(SUM(clicks), SUM(impressions)) * 100, 2) AS ctr_pct,
  ROUND(SAFE_DIVIDE(SUM(sum_position), SUM(impressions)), 1) AS avg_position
FROM `your-gcp-project.search_console.searchdata_url_impression`
WHERE url LIKE '%{{LP_SLUG}}%'
  AND data_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
  AND clicks > 0
GROUP BY query, url
ORDER BY clicks DESC
LIMIT 25;

-- D2: All organic URLs related to this LP topic (to find the organic equivalent)
-- Use: Discover if there's a separate organic-facing page for the same topic
SELECT
  url,
  SUM(clicks) AS clicks,
  SUM(impressions) AS impressions,
  ROUND(SAFE_DIVIDE(SUM(clicks), SUM(impressions)) * 100, 2) AS ctr_pct
FROM `your-gcp-project.search_console.searchdata_url_impression`
WHERE url LIKE '%{{LP_SLUG}}%'
  AND data_date >= DATE_SUB(CURRENT_DATE(), INTERVAL {{DAYS}} DAY)
GROUP BY url
ORDER BY clicks DESC
LIMIT 10;
