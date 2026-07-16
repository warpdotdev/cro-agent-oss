# Slack Configuration

Only skills that run in the `experiment-bud` environment (with `EXPERIMENT_BUD_SLACK_BOT_TOKEN`) should read this file. Silent skills (page_registry_sync, research, owner_sync) must NOT reference this file.

## Token — READ THIS FIRST

**The ONLY Slack token you may use is `$EXPERIMENT_BUD_SLACK_BOT_TOKEN`.** This env var is provided as an Oz team secret and maps to the `experiment-bud` Slack app (bot user `@your-bot`, `SLACK_BOT_USER_ID`).

**Hard rules — no exceptions:**

1. If `$EXPERIMENT_BUD_SLACK_BOT_TOKEN` is **unset or empty**, STOP. Do not post. Do not retry with another variable. Print the error to the agent session output and exit.
2. Do **NOT** use, read, or fall back to any of the following, even if they appear in the environment:
   - `$SLACK_BOT_TOKEN`
   - `$SLACK_TOKEN`
   - `$SLACK_APP_TOKEN`
   - `$OTHER_APP_SLACK_BOT_TOKEN` (or any other `OTHER_APP_*` variable)
   - Any other `*_SLACK_*` or `*_BOT_TOKEN` variable
   - Any webhook URL (no `SLACK_WEBHOOK_URL`, `hooks.slack.com/*`)
3. Do not invent alternative tokens, do not prompt the user for one, and do not scaffold a post with a placeholder token. If the var is missing, fix the Oz secret — do not work around it.

A misattributed post (e.g. appearing as a different Slack app) almost always means one of these fallbacks was used. Treat that as a bug.

## Channels

- **Production channel**: `#your-notifications-channel` (`SLACK_NOTIFICATIONS_CHANNEL_ID`)
- **Weekly recap channel**: `#your-recap-channel` (`SLACK_RECAP_CHANNEL_ID`) — only the `weekly_recap` skill posts here
- **Test/dry-run channel**: `#your-test-channel` (`SLACK_TEST_CHANNEL_ID`)

## Page Owners

Every page in the **Page Registry** has an `Owner` select field that names the team member responsible for that page. Agents look up the owner's Slack ID and tag them in page-specific Slack posts.

The Owner -> Slack ID mapping is maintained in **`references/owners.py`** — that file is the single source of truth.

**Resolving a mention from a skill** (preferred — zero ambiguity):

```bash
owner_mention=$(python3 .warp/skills/cro/references/owners.py "$OWNER_LABEL")
```

From Python:

```python
import sys
sys.path.insert(0, '.warp/skills/cro/references')
from owners import slack_mention
owner_mention = slack_mention(owner_label)  # "<@U...>" or ""
```

**Lookup rules:**

1. Fetch the Page Registry entry for the experiment's `Page`. Read the `Owner` select label.
2. Pass it through `owners.slack_mention()` (or the CLI). The helper returns `<@{slack_id}>` or an empty string.
3. **If the result is empty** (no `Owner` set, or the label is not in `owners.py`), post the message **without** an @-mention.

## Canonical Post Snippet

Use this snippet (or a direct translation of it) for every Slack post. It enforces the fail-fast rule above.

```python
import json, os, sys, urllib.request

token = os.environ.get('EXPERIMENT_BUD_SLACK_BOT_TOKEN', '').strip()
if not token:
    print(
        "FATAL: EXPERIMENT_BUD_SLACK_BOT_TOKEN is unset. "
        "Refusing to post to Slack. Do NOT fall back to any other token.",
        file=sys.stderr,
    )
    sys.exit(1)

payload = {
    'channel': 'SLACK_NOTIFICATIONS_CHANNEL_ID',  # #your-notifications-channel
    'text': message_text,
}
if thread_ts:                   # reply into the experiment's thread when present
    payload['thread_ts'] = thread_ts

req = urllib.request.Request(
    'https://slack.com/api/chat.postMessage',
    data=json.dumps(payload).encode('utf-8'),
    headers={
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json; charset=utf-8',
    },
)
with urllib.request.urlopen(req) as resp:
    result = json.loads(resp.read().decode('utf-8'))
    if not result.get('ok'):
        print(f"Slack post failed: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
slack_ts = result['ts']  # use for Slack Thread TS protocol below
```

## Slack Thread TS Protocol

Every skill that posts to Slack for an experiment MUST follow this protocol:

1. Read the Roadmap & Backlog entry's `Slack Thread TS` field.
2. **If TS exists**: call `conversations.replies` on it to verify the parent message still exists.
   - **Parent exists** — reply to that thread (`thread_ts` parameter).
   - **Parent is missing** — treat the TS as invalid: post a new top-level message, then write the new `ts` back to the entry's `Slack Thread TS` field.
3. **If TS is empty**: post a new message to #your-notifications-channel, then immediately write the returned `ts` back to the entry's `Slack Thread TS` field in Notion.

### Validation helper

```python
import json, os, urllib.parse, urllib.request

def resolve_thread_ts(stored_ts: str | None, channel: str = 'SLACK_NOTIFICATIONS_CHANNEL_ID') -> str | None:
    """Return stored_ts if the parent message still exists, else None."""
    if not stored_ts:
        return None
    token = os.environ.get('EXPERIMENT_BUD_SLACK_BOT_TOKEN', '').strip()
    if not token:
        raise RuntimeError('EXPERIMENT_BUD_SLACK_BOT_TOKEN is unset')
    qs = urllib.parse.urlencode({'channel': channel, 'ts': stored_ts, 'limit': 1})
    req = urllib.request.Request(
        f'https://slack.com/api/conversations.replies?{qs}',
        headers={'Authorization': f'Bearer {token}'},
    )
    with urllib.request.urlopen(req) as resp:
        r = json.loads(resp.read().decode('utf-8'))
    if r.get('ok') and r.get('messages'):
        return stored_ts
    return None
```
