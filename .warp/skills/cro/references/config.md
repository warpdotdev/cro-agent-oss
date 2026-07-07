# CRO Shared Configuration

Shared settings for all CRO skills. This file contains Notion, BigQuery, and repository configuration only.

This file contains Notion, BigQuery, and repository configuration only.

## Notion

- **CRO Experiment Agent page ID**: `NOTION_CRO_AGENT_PAGE_ID`
- **Notion token**: `$NOTION_INTEGRATION_TOKEN`
- **Notion API version**: `2022-06-28`
- **Databases** (all children of the CRO Experiment Agent page):
  - **Page Registry**: `NOTION_PAGE_REGISTRY_DB_ID` — source of truth for all marketing-site pages in scope
  - **Knowledge Base**: `NOTION_KNOWLEDGE_BASE_DB_ID` — per-page insights
  - **Analysis Log**: `NOTION_ANALYSIS_LOG_DB_ID` — research and experiment analysis reports
  - **Roadmap & Backlog**: `NOTION_ROADMAP_DB_ID` — experiment hypotheses and lifecycle
- **Reports page**: `NOTION_REPORTS_PAGE_ID` — parent page for all analysis report subpages

## Data Access (SQL Queries)

There are two ways to run SQL queries against BigQuery. Try them in order:

**1. BigQuery via `bq` CLI (preferred)**

Requires `$GOOGLE_OAUTH_TOKEN` (Oz team secret):
```bash
# IMPORTANT: disable shell tracing (set +x) and verbose gcloud output before running
# to prevent the token value from appearing in agent session logs.
if [ -n "$GOOGLE_OAUTH_TOKEN" ]; then
  echo "$GOOGLE_OAUTH_TOKEN" | gcloud auth login --cred-file=/dev/stdin 2>/dev/null || \
  echo "$GOOGLE_OAUTH_TOKEN" > /tmp/gcloud_token.json && gcloud auth activate-service-account --key-file=/tmp/gcloud_token.json 2>/dev/null && rm -f /tmp/gcloud_token.json
  gcloud config set project your-gcp-project 2>/dev/null
  bq query --nouse_legacy_sql 'SELECT 1'
fi
```
If this works, use `bq query --nouse_legacy_sql --format=json '<SQL>'` for all queries.

**2. Metabase API (fallback)**

If BigQuery auth fails, use `$METABASE_API_KEY` (Oz team secret):
```bash
curl -s -X POST "https://metabase.example.com/api/dataset" \
  -H "x-api-key: $METABASE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "database": 2,
    "type": "native",
    "native": { "query": "SELECT 1" }
  }'
```
Database ID `2` here is an example — set it to the BigQuery database id in your Metabase instance. Parse results from `data.rows`.

**If neither works, stop and report the issue. Do not try other methods.**

## Google Ads API (for Keyword Planner)

Credentials available as Oz team secrets:
- `$GOOGLE_ADS_CLIENT_ID`
- `$GOOGLE_ADS_CLIENT_SECRET`
- `$GOOGLE_ADS_REFRESH_TOKEN`
- `$GOOGLE_ADS_DEVELOPER_TOKEN`
- `$GOOGLE_ADS_CUSTOMER_ID`

Google Ads customer ID `ADS_CUSTOMER_ID` is the suffix on all BigQuery Google Ads table names.

## Repositories in the Oz Environment

- `experiment-bud/` — this repo (skills, references, scripts)
- `your-marketing-site/` — marketing site (Next.js 15 + Sanity). Holds LP markdown content (`src/content/pages/<slug>.md`), the AB framework (`src/lib/ab/`), code-defined experiments (`src/lib/ab/experiments/*.experiment.ts`, collected by `experiments/index.ts`), and the middleware that serves variants (`src/middleware.ts`). Sanity is the runtime source of truth; markdown is the version-controlled seed and local/emergency fallback only. Vercel previews and production fail closed unless `SANITY_PAGE_MARKDOWN_FALLBACK_ENABLED=true` is explicitly set. Default branch: `main`. GitHub: `your-org/your-marketing-site`.
- `dbt/` — dbt models (for understanding table schemas and lineage)

### Rudderstack telemetry sources (unified history)

v3 inherits the legacy v1 source (`your-rudderstack-source`). v2 used `your-legacy-rudderstack-source` and stops flowing at cutover; historical rows remain in BQ.

When writing queries that need unified v1 + v2 + v3 coverage, filter with:

```sql
telemetry_source IN ('your-rudderstack-source', 'your-legacy-rudderstack-source')
```

This is permanent — do not remove it even after v2 goes quiet.

## Status Labels

Before filtering or updating the Roadmap & Backlog `Status` field, always fetch the database schema and resolve the live labels. The current labels are:

`0-archived`, `1-proposed`, `2-prioritized`, `3-building`, `4-ready for review`, `5-live:validating`, `6-live:running`, `7-analyzing`, `8-no-ship`, `8-inconclusive`, `9-shipped`

Agents never set status to `2-prioritized` — only a human does. General agents must not write production Sanity; Experiment Bud has a narrow exception for experiment lifecycle artifacts it owns: generated variant pages at launch, matching experiment documents during post-deploy cleanup, and the control page only when shipping a winning variant after the ship/kill deployment is live. Do not create active production Sanity experiments before merge, do not delete variant pages before the ship/kill deployment is live, and do not run broad production pushes.

## Experiment Scope

Experiment Bud owns CRO experiments only: landing-page content, messaging, layout, CTA, social proof, visual hierarchy, and conversion-flow tests whose primary success metric is a conversion event from the Page Registry.

SEO-only tests are out of scope and must not enter or continue through the autonomous CRO lifecycle. A hypothesis is SEO-only when the proposed change primarily targets search indexing/ranking/crawler presentation rather than visitor conversion behavior. Examples include:
- HTML title tags, meta descriptions, Open Graph/Twitter metadata, canonical tags, robots/noindex, sitemap, structured data, schema.org, JSON-LD, or crawler-specific routing.
- Keyword targeting, SERP positioning, snippet optimization, AI Overview/AI-search visibility, or indexing/crawlability changes.
- URL/canonicalization changes whose purpose is search consolidation rather than an on-page conversion experience.

Organic-search data is still useful evidence for CRO. Agents may use SEO/organic queries to identify visitor intent and propose CRO-safe landing-page tests, such as hero copy, CTA, proof, layout, or section-order changes. Do not create a Roadmap & Backlog hypothesis when the change itself is SEO-only; record it as an insight instead.

When an existing Roadmap & Backlog entry is clearly SEO-only:
- `1-proposed`, `2-prioritized`, `3-building`, or unmerged `4-ready for review`: set `Status` to `0-archived`, log the reason in the agent session, and do not post to Slack.
- `5-live:validating`, `6-live:running`, or `7-analyzing`: do not silently ship/kill or modify production artifacts. Log that the SEO-only live experiment needs human cleanup and skip routine CRO automation for that entry.
