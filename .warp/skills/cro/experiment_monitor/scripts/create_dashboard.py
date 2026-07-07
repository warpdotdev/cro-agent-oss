#!/usr/bin/env python3
"""
Create a Metabase dashboard for a CRO experiment.

Usage:
    python3 create_dashboard.py \
        --experiment-id example-hero-copy \
        --page-path /example-landing-page \
        --experiment-title "AI-focused hero messaging" \
        --days 230

Requires METABASE_API_KEY environment variable.

Outputs the dashboard URL to stdout on success.
"""

import argparse
import json
import os
import sys
import urllib.request

BASE_URL = os.environ.get("METABASE_BASE_URL", "https://metabase.example.com")
DATABASE_ID = int(os.environ.get("METABASE_DATABASE_ID", "1"))  # BigQuery database id in Metabase
# Existing Metabase collection for experiment dashboards.
COLLECTION_ID = int(os.environ.get("METABASE_COLLECTION_ID", "0"))  # collection to store dashboards in


def api(method, path, body=None):
    """Make a Metabase API request."""
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "x-api-key": os.environ["METABASE_API_KEY"],
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------

def get_collection_id():
    """Return the fixed collection ID for experiment dashboards."""
    return COLLECTION_ID


# ---------------------------------------------------------------------------
# Card (saved question) definitions
# ---------------------------------------------------------------------------

def card_cumulative_enrollments(experiment_id, days):
    return {
        "name": f"Cumulative Enrollments — {experiment_id}",
        "display": "line",
        "visualization_settings": {
            "graph.x_axis.title_text": "Date",
            "graph.y_axis.title_text": "Cumulative Visitors",
        },
        "dataset_query": {
            "database": DATABASE_ID,
            "type": "native",
            "native": {
                "query": f"""
WITH daily AS (
  SELECT
    DATE(timestamp) AS day,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    COUNT(DISTINCT anonymous_id) AS new_visitors
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{experiment_id}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
  GROUP BY day, variant_id
)
SELECT
  day,
  variant_id,
  SUM(new_visitors) OVER (PARTITION BY variant_id ORDER BY day) AS cumulative_visitors
FROM daily
ORDER BY day, variant_id
"""
            },
        },
    }


def card_conversion_rate(experiment_id, days):
    return {
        "name": f"Conversion Rate by Variant — {experiment_id}",
        "display": "bar",
        "visualization_settings": {
            "graph.x_axis.title_text": "Variant",
            "graph.y_axis.title_text": "Download CVR %",
        },
        "dataset_query": {
            "database": DATABASE_ID,
            "type": "native",
            "native": {
                "query": f"""
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    DATE(MIN(timestamp)) AS first_seen_date
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{experiment_id}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
  GROUP BY anonymous_id, variant_id
)
SELECT
  a.variant_id,
  COUNT(DISTINCT a.anonymous_id) AS visitors,
  COUNTIF(c.did_download_same_day = TRUE) AS downloads,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_download_same_day = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS download_cvr_pct,
  COUNTIF(c.did_on_page_download_cta_click = TRUE) AS cta_clicks,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_on_page_download_cta_click = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS cta_click_rate_pct
FROM ab_assignments a
LEFT JOIN `your-gcp-project.analytics.website_conversion` c
  ON a.anonymous_id = c.anonymous_id AND c.pageview_date = a.first_seen_date
GROUP BY a.variant_id
ORDER BY a.variant_id
"""
            },
        },
    }


def card_daily_cvr_trend(experiment_id, days):
    return {
        "name": f"Daily CVR Trend — {experiment_id}",
        "display": "line",
        "visualization_settings": {
            "graph.x_axis.title_text": "Date",
            "graph.y_axis.title_text": "Download CVR %",
        },
        "dataset_query": {
            "database": DATABASE_ID,
            "type": "native",
            "native": {
                "query": f"""
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    DATE(MIN(timestamp)) AS first_seen_date
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{experiment_id}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
  GROUP BY anonymous_id, variant_id
)
SELECT
  a.first_seen_date AS day,
  a.variant_id,
  COUNT(DISTINCT a.anonymous_id) AS visitors,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_download_same_day = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS download_cvr_pct
FROM ab_assignments a
LEFT JOIN `your-gcp-project.analytics.website_conversion` c
  ON a.anonymous_id = c.anonymous_id AND c.pageview_date = a.first_seen_date
GROUP BY day, a.variant_id
ORDER BY day, a.variant_id
"""
            },
        },
    }


def card_enrollment_split(experiment_id, days):
    return {
        "name": f"Enrollment Split — {experiment_id}",
        "display": "table",
        "visualization_settings": {},
        "dataset_query": {
            "database": DATABASE_ID,
            "type": "native",
            "native": {
                "query": f"""
WITH totals AS (
  SELECT
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    COUNT(DISTINCT anonymous_id) AS visitors
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{experiment_id}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
  GROUP BY variant_id
)
SELECT
  variant_id,
  visitors,
  ROUND(visitors * 100.0 / SUM(visitors) OVER (), 2) AS pct_of_total
FROM totals
ORDER BY variant_id
"""
            },
        },
    }


def card_paid_organic_breakout(experiment_id, days):
    return {
        "name": f"Paid vs Organic Breakout — {experiment_id}",
        "display": "table",
        "visualization_settings": {},
        "dataset_query": {
            "database": DATABASE_ID,
            "type": "native",
            "native": {
                "query": f"""
WITH ab_assignments AS (
  SELECT
    anonymous_id,
    JSON_EXTRACT_SCALAR(nested_properties, '$.ab_variant_id') AS variant_id,
    DATE(MIN(timestamp)) AS first_seen_date
  FROM `your-gcp-project.events.pages`
  WHERE JSON_EXTRACT_SCALAR(nested_properties, '$.ab_experiment_id') = '{experiment_id}'
    AND timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {days} DAY)
  GROUP BY anonymous_id, variant_id
)
SELECT
  a.variant_id,
  c.is_paid,
  COUNT(DISTINCT a.anonymous_id) AS visitors,
  COUNTIF(c.did_download_same_day = TRUE) AS downloads,
  ROUND(SAFE_DIVIDE(COUNTIF(c.did_download_same_day = TRUE), COUNT(DISTINCT a.anonymous_id)) * 100, 2) AS download_cvr_pct
FROM ab_assignments a
LEFT JOIN `your-gcp-project.analytics.website_conversion` c
  ON a.anonymous_id = c.anonymous_id AND c.pageview_date = a.first_seen_date
GROUP BY a.variant_id, c.is_paid
ORDER BY a.variant_id, c.is_paid DESC
"""
            },
        },
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Create a Metabase dashboard for a CRO experiment")
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--page-path", required=True)
    parser.add_argument("--experiment-title", required=True)
    parser.add_argument("--days", type=int, default=240, help="Lookback window for queries")
    args = parser.parse_args()

    if "METABASE_API_KEY" not in os.environ:
        print("ERROR: METABASE_API_KEY environment variable is required", file=sys.stderr)
        sys.exit(1)

    collection_id = get_collection_id()

    # Create dashboard
    dashboard = api("POST", "/api/dashboard", {
        "name": f"CRO: {args.experiment_title}",
        "description": f"Experiment: {args.experiment_id} on {args.page_path}",
        "collection_id": collection_id,
    })
    dashboard_id = dashboard["id"]

    # Create cards and collect them for the dashboard layout
    card_defs = [
        card_cumulative_enrollments(args.experiment_id, args.days),
        card_conversion_rate(args.experiment_id, args.days),
        card_daily_cvr_trend(args.experiment_id, args.days),
        card_enrollment_split(args.experiment_id, args.days),
        card_paid_organic_breakout(args.experiment_id, args.days),
    ]

    dashboard_cards = []
    for i, card_def in enumerate(card_defs):
        card_def["collection_id"] = collection_id
        card = api("POST", "/api/card", card_def)

        # Layout: 2 cards per row, each 9 units wide, 6 units tall
        row = i // 2
        col = (i % 2) * 9
        dashboard_cards.append({
            "id": -1 * (i + 1),  # temporary negative ID for new cards
            "card_id": card["id"],
            "row": row * 6,
            "col": col,
            "size_x": 9 if i < 4 else 18,  # last card spans full width
            "size_y": 6,
        })

    # Add cards to dashboard
    api("PUT", f"/api/dashboard/{dashboard_id}", {
        "dashcards": dashboard_cards,
    })

    dashboard_url = f"{BASE_URL}/dashboard/{dashboard_id}"
    print(dashboard_url)


if __name__ == "__main__":
    main()
