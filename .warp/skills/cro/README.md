# CRO Experiment System

Autonomous A/B testing pipeline for your marketing-site pages. Agents research pages, propose hypotheses, build experiments, monitor results, and analyze outcomes — 24/7 with humans in the loop for approvals.

## The Loop

```
┌─────────────────┐     ┌──────────┐     ┌───────┐
│ page_registry    │────▶│ research │────▶│ HUMAN │
│ _sync (daily)    │     │ agent    │     │ review│
└─────────────────┘     └──────────┘     └───┬───┘
        ▲                                    │
        │                         ┌──────────┘
        │                                         ▼
        │                              ┌─────────────────────┐
        │                              │ 2-prioritized (human)│
        │                              │ 0-archived (human)   │
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ backlog_monitor      │
        │                              │ (2x/day) dispatches  │
        │                              │ → 3-building         │
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ build agent         │
        │                              │ creates PR + dash   │
        │                              │ → 4-ready for review│
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ HUMAN merges PR     │
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ experiment_monitor   │
        │                              │ (2x/day)            │
        │                              │ 5-live:validating   │
        │                              │ → 6-live:running    │
        │                              │ → 7-analyzing       │
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ analyze agent       │
        │                              │ report + ship/kill  │
        │                              │ PR → Slack result   │
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ HUMAN merges PR     │
        │                              └──────────┬──────────┘
        │                                         │
        │                              ┌──────────▼──────────┐
        │                              │ experiment_monitor   │
        │                              │ detects merge →     │
        │                              │ 9-shipped / 8-no-ship│
        │                              └──────────┬──────────┘
        │                                         │
        └─────────────────────────────────────────┘
                  backlog_monitor sees page idle,
                  chains to next experiment or
                  triggers more research
```

## Skills (8)

| Skill | Trigger | What it does |
|---|---|---|
| **page_registry_sync** | Daily cron | Updates traffic, CVR, Research Status; posts research digest to Slack |
| **research** | Notion webhook (Research Status change) | Analyzes a page, writes insights + hypotheses to Notion (no Slack) |
| **backlog_monitor** | 2x/day cron (pass 1) | Dispatches builds, notifies idle experiment-eligible pages needing prioritization |
| **build** | Notion webhook (Status → 3-building) | Creates experiment PR at 50/50, Metabase dashboard |
| **experiment_monitor** | 2x/day cron (pass 2) | Manages post-merge lifecycle: validation → running → conclusion |
| **analyze** | Notion webhook (Status → 7-analyzing) | Full analysis, report, ship/kill PR, Slack result |
| **weekly_recap** | Friday cron | Posts weekly CRO recap to #your-recap-channel |
| **owner_sync** | Notion webhook (Owner change) | Propagates Owner from Page Registry to Roadmap entries (no Slack) |

## Scheduled Agents

| Schedule | Cron | Oz Link |
|---|---|---|
| cro-page-registry-sync | `0 6 * * *` (daily 6 AM UTC) | [View](https://your-oz-host.example.com/schedules/SCHEDULE_ID_PAGE_REGISTRY_SYNC) |
|| cro-monitor | `0 13,19 * * 1-5` (weekdays at 8 AM & 2 PM CT / 13:00 & 19:00 UTC) | [View](https://your-oz-host.example.com/schedules/SCHEDULE_ID_MONITOR) |
|| cro-weekly-recap | `0 14 * * 5` (Friday 9 AM CT / 14:00 UTC) | [View](https://your-oz-host.example.com/schedules/SCHEDULE_ID_WEEKLY_RECAP) |

## Notion Automations (4 webhooks)

All point to `https://your-webhook-host.example.com/webhooks/`:

| Automation | Database | Trigger | Webhook |
|---|---|---|---|
| Research | Page Registry | Research Status → `never-researched`, `generate-more-hypotheses`, or `examine-hit-rate` | `notion-cro-research` |
| Owner Sync | Page Registry | Owner field changed | `notion-cro-owner-sync` |
| Build | Roadmap & Backlog | Status → `3-building` | `notion-cro-build` |
| Analyze | Roadmap & Backlog | Status → `7-analyzing` | `notion-cro-analyze` |

## Human Touchpoints

Each page has an `Owner` in the Page Registry. The owner of a page is the human in the loop for that page's experiments at 3 points:

1. **Prioritize hypotheses** — Agent proposes hypotheses and posts to #your-notifications-channel tagging the page owner only when the page is experiment-eligible. Pages with `Research Status` = `low-traffic`, `cro-excluded`, or `needs-primary-metric` are skipped silently. The owner reviews in the Roadmap & Backlog and sets status to `2-prioritized` (approve) or `0-archived` (reject). Agents never prioritize.

2. **Review build PRs** — Build agent creates a PR with the experiment at 50/50 and tags the page owner. The owner reviews the PR. After approval, Experiment Bud seeds only the production variant page, then enables merge. The code-defined experiment goes live immediately when the PR deploys; agents must not create an active production Sanity experiment before merge.

3. **Review ship/kill PRs** — Analyze agent creates a PR that either ships the winning variant or reverts to control and tags the page owner. The owner reviews and merges the code/markdown cleanup. After that deployment is live, Experiment Bud applies the narrowly-scoped production Sanity cleanup/promotion.

The `Owner` select labels are mapped to Slack user IDs in `references/config.md` → Page Owners. Pages with no `Owner` get the same Slack posts, just without an @-mention. General agents do not write production Sanity, but Experiment Bud has a narrow exception for experiment lifecycle artifacts it owns: generated variant pages at launch, matching experiment documents during cleanup, and the control page only when shipping a winning variant.

## Slack

Only 4 types of messages are permitted across CRO Slack channels:

### Type 1: Research digest (`#your-notifications-channel`)
Posted by `page_registry_sync` when research is triggered. One bullet per owner with their pages listed inline. Only posts if at least one researched page has an Owner.

### Type 2: Idle page notification (`#your-notifications-channel`)
Posted by `backlog_monitor` when an experiment-eligible page has proposed hypotheses but none prioritized. Tags the page owner and asks them to choose the next experiment in Roadmap by prioritizing an existing idea or adding a new one with status `2-prioritized`. Low-traffic pages are skipped because they do not have enough volume to support experiments. These notifications are deduped by page path: if an existing top-level idle reminder for the same page is already present in the channel, subsequent cron runs skip posting another copy.

### Type 3: Experiment threads (`#your-notifications-channel`)
Each experiment gets a single thread. The build agent's message starts the thread:

```
🧪  Experiment ready for review — PR link (build) ← thread parent, tags owner
🚀  Experiment live at 50/50 (experiment_monitor)
✅  Validation passed (experiment_monitor)
⚠️  Validation issue (experiment_monitor, only if problems)
⏳  Build/Ship-Kill PR awaiting merge (experiment_monitor, only if >24h)
🟢  Experiment Complete — result + ship/kill PR (analyze) ← tags owner
```

### Type 4: Weekly recap (`#your-recap-channel`)
Posted by `weekly_recap` every Friday 9 AM CT. Aggregate summary: experiments concluded, ship count, estimated impact. This is the ONLY CRO message in #your-recap-channel.

**No other messages are permitted in either channel.** Page-specific posts tag the page's `Owner` (resolved via `references/owners.py`). If no Owner is set, posts go out without an @-mention.

## Status Lifecycle

```
1-proposed → 2-prioritized (human) → 3-building → 4-ready for review
→ 5-live:validating → 6-live:running → 7-analyzing
→ 9-shipped / 8-no-ship / 8-inconclusive

0-archived (human can set at any time)
```

## Key Config Files

- `references/config.md` — Notion IDs, Slack config, data access, Slack Thread TS protocol
- `references/owners.py` — Owner select label → Slack user ID lookup; importable + CLI helper for `{owner_mention}`
- `references/seed_owners.py` — Self-driving refresh tool: pulls live Notion Owner options + Slack `users.list`, merges new names into `owners.py` while preserving manual ID overrides. Run `... --apply` whenever ownership changes.
- `references/priors.yaml` — RICE scoring priors, statistical defaults, Bayesian thresholds
- `research/scripts/research_queries.sql` — BigQuery queries for page research
- `experiment_monitor/scripts/experiment.py` — Frequentist + Bayesian stats (shared by build, monitor, analyze)
- `experiment_monitor/scripts/monitoring_queries.sql` — BigQuery queries for experiment monitoring

## Notion Databases

All under the [CRO Experiment Agent page](https://www.notion.so/your-workspace/NOTION_CRO_AGENT_PAGE_ID):

- **[Page Registry](https://www.notion.so/your-workspace/NOTION_PAGE_REGISTRY_DB_ID)** — Source of truth for all pages. Traffic, CVR, Primary Metric, Owner, Research Status.
- **[Roadmap & Backlog](https://www.notion.so/your-workspace/NOTION_ROADMAP_DB_ID)** — Experiment hypotheses and lifecycle. Status drives the entire pipeline.
- **[Knowledge Base](https://www.notion.so/your-workspace/NOTION_KNOWLEDGE_BASE_DB_ID)** — Insights from research and experiments.
- **[Analysis Log](https://www.notion.so/your-workspace/NOTION_ANALYSIS_LOG_DB_ID)** — Record of every research and experiment analysis.
- **[Reports](https://www.notion.so/your-workspace/NOTION_REPORTS_PAGE_ID)** — Full analysis report subpages.

## Experiment Methodology

### Frequentist vs Bayesian

The build agent picks the method automatically using the **7-day rule**:

- Calculate how long a frequentist test would need (based on baseline CVR, 5% MDE, daily traffic)
- If **≤ 7 days** → **frequentist** (fixed sample size, p < 0.05 to ship)
- If **> 7 days** → **Bayesian** (7-day timebox with early stopping)

This means high-traffic pages get rigorous frequentist tests, and lower-traffic pages get time-boxed Bayesian tests that can still detect large effects.

### Conclusion Criteria

**Frequentist:** experiment concludes when both variants reach the target sample size (calculated at build time). Then a two-proportion z-test determines the result.

**Bayesian:** the experiment runs up to 7 days. It can conclude early if:
- **Ship:** P(variant > control) ≥ 90% AND expected uplift ≥ 5%
- **Kill:** P(variant > control) ≤ 20%

At the 7-day limit, a relaxed threshold applies: ship if P ≥ 60% and uplift ≥ 5%, otherwise kill.

Critically, **no decision is made until each variant has ≥ 200 visitors**. Below that, the posterior is too noisy to trust.

### Ship vs No-Ship

| Outcome | Frequentist | Bayesian |
|---|---|---|
| **Ship** | Positive lift, p < 0.05 | P(variant > control) ≥ 90%, uplift ≥ 5% |
| **No-ship** | Negative lift or p ≥ 0.05 | P(variant > control) ≤ 20%, or day limit with weak evidence |
| **Inconclusive** | p ≥ 0.05, directional but not significant | — |

The `experiment.py` script handles all threshold logic. Skills just read the `recommendation` or `decision` field from its output.

### What Ships and Kills Mean in Practice

- **Ship:** variant content replaces control permanently. The experiment config is removed and the variant page becomes the new default.
- **No-ship / Kill:** experiment config is removed, variant page is deleted, control stays as-is.
- Both outcomes generate a PR that the team reviews before merging.

## Environments

CRO skills run in two separate Oz environments to enforce Slack credential isolation:

**`cro-silent`** (`CRO_SILENT_ENV_ID`) — No `EXPERIMENT_BUD_SLACK_BOT_TOKEN`. Skills physically cannot post to Slack.
- page_registry_sync, research, owner_sync

**`experiment-bud`** (`CRO_MAIN_ENV_ID`) — Has Slack token. Only skills permitted to post.
- backlog_monitor, build, experiment_monitor, analyze, weekly_recap

Silent skills reference only `config.md`. Posting skills reference both `config.md` and `config-slack.md`.

## Guardrails

- **Slack credential isolation** — silent skills run without `EXPERIMENT_BUD_SLACK_BOT_TOKEN` and have no Slack references in their skill files or config
- **One experiment per page** — backlog_monitor enforces this before dispatching builds
- **Minimum 50 daily pageviews for research** — pages below this threshold get Research Status `low-traffic` and are skipped
- **200 visitors/variant minimum** — Bayesian experiments won't ship/kill until each variant has ≥200 visitors
- **Primary Metric required** — if a page has no Primary Metric, agents set its Research Status to `needs-primary-metric` and skip research/build
- **Owner is human-managed** — agents read it for Slack mentions but never write to it
- **Agents never prioritize** — only humans set `2-prioritized`
- **Never push to `main`** — all changes to `your-org/your-marketing-site` go through PRs
