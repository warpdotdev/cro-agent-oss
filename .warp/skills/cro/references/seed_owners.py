"""Sync `owners.py` from the live Notion Page Registry + Slack workspace.

Run this whenever the team adds, removes, or renames an `Owner` select option
in the Page Registry. The script is **merge-by-default**: it preserves every
existing entry in `owners.py` (so manual overrides stick) and only auto-fills
entries for Notion labels that aren't yet in `OWNERS`.

What each run does:
1. Reads the live Owner select options from the Page Registry.
2. Reads the current `OWNERS` dict from `owners.py`.
3. Pulls every active, non-bot member from Slack via `users.list`.
4. For each Notion label not already in `OWNERS`, matches it to a Slack user
   by trying the user's real_name, profile.display_name, profile.real_name,
   and the email-local-part (in that order, case-insensitive, prefix-aware,
   then token-substring as a last resort).
5. Drops any `OWNERS` entry whose label no longer exists in Notion.
6. Prints a categorized diff: kept / added / dropped / unmatched. With
   `--apply`, rewrites `owners.py` with the merged result.

The auto-matcher is naive (first-name collisions and unusual Slack handles
will mis-resolve), so the merge default is intentional: once a manual ID is
in `OWNERS`, the script will not silently change it. Pass `--overwrite` to
ignore existing entries and rebuild the mapping entirely from auto-match.

Required env:
- $NOTION_INTEGRATION_TOKEN
- $EXPERIMENT_BUD_SLACK_BOT_TOKEN  (must include the `users:read` scope;
  add it at https://api.slack.com/apps -> experiment-bud -> OAuth &
  Permissions, then Reinstall to Workspace)

Usage:
    # Preview what would change (safe, no writes):
    python3 .warp/skills/cro/references/seed_owners.py

    # Apply the merge to owners.py:
    python3 .warp/skills/cro/references/seed_owners.py --apply

    # Full refresh, ignoring existing OWNERS entries:
    python3 .warp/skills/cro/references/seed_owners.py --apply --overwrite
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PAGE_REGISTRY_DB = "NOTION_PAGE_REGISTRY_DB_ID"
NOTION_VERSION = "2022-06-28"

THIS_DIR = Path(__file__).resolve().parent
OWNERS_PATH = THIS_DIR / "owners.py"


def _http_json(url: str, *, headers: dict, data: bytes | None = None, method: str = "GET") -> dict:
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_notion_owner_options(token: str) -> list[str]:
    """Return the live Owner select option labels from the Page Registry."""
    db = _http_json(
        f"https://api.notion.com/v1/databases/{PAGE_REGISTRY_DB}",
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
        },
    )
    owner = db.get("properties", {}).get("Owner", {})
    if owner.get("type") != "select":
        raise RuntimeError("Page Registry has no 'Owner' select property")
    return [o["name"] for o in owner["select"]["options"]]


def fetch_slack_users(token: str) -> list[dict]:
    """Return active, non-bot, non-deleted members of the Slack workspace."""
    users: list[dict] = []
    cursor = ""
    while True:
        params = {"limit": "200"}
        if cursor:
            params["cursor"] = cursor
        url = "https://slack.com/api/users.list?" + urllib.parse.urlencode(params)
        resp = _http_json(url, headers={"Authorization": f"Bearer {token}"})
        if not resp.get("ok"):
            raise RuntimeError(f"Slack users.list failed: {resp.get('error')}")
        for u in resp.get("members", []):
            if u.get("deleted") or u.get("is_bot") or u.get("id") == "USLACKBOT":
                continue
            users.append(u)
        cursor = resp.get("response_metadata", {}).get("next_cursor") or ""
        if not cursor:
            break
    return users


def _candidate_strings(user: dict) -> list[str]:
    """Names + email-local that the matcher will compare against the Notion label."""
    profile = user.get("profile", {}) or {}
    fields = [
        user.get("real_name"),
        profile.get("display_name"),
        profile.get("display_name_normalized"),
        profile.get("real_name"),
        profile.get("real_name_normalized"),
        user.get("name"),  # legacy handle
    ]
    email = profile.get("email") or ""
    if "@" in email:
        fields.append(email.split("@", 1)[0])
    return [f.strip() for f in fields if f and f.strip()]


def match_label(label: str, users: list[dict]) -> dict | None:
    """Find the most likely Slack user for a Notion Owner label.

    Tries exact case-insensitive match first, then prefix match (e.g. "Hong Yi"
    matches a user whose real_name starts with "Hong Yi"), then a substring
    match on the lowercased label tokens.
    """
    needle = label.strip().lower()
    needle_tokens = needle.split()

    # 1. Exact match on any candidate string.
    for u in users:
        for c in _candidate_strings(u):
            if c.lower() == needle:
                return u

    # 2. Prefix match (label is the start of a candidate).
    for u in users:
        for c in _candidate_strings(u):
            if c.lower().startswith(needle):
                return u

    # 3. All label tokens appear in some candidate.
    for u in users:
        for c in _candidate_strings(u):
            cl = c.lower()
            if all(tok in cl for tok in needle_tokens):
                return u

    return None


_OWNERS_BLOCK_RE = re.compile(
    r"OWNERS:\s*dict\[str,\s*str\]\s*=\s*(\{[^}]*\})", re.DOTALL
)


def load_existing_owners() -> dict[str, str]:
    """Parse the current OWNERS dict out of owners.py without importing it."""
    src = OWNERS_PATH.read_text()
    m = _OWNERS_BLOCK_RE.search(src)
    if not m:
        raise RuntimeError("Could not locate OWNERS dict block in owners.py")
    return dict(ast.literal_eval(m.group(1)))


def render_owners_py(mapping: dict[str, str]) -> str:
    """Produce the new contents of owners.py with mapping inlined into OWNERS."""
    if mapping:
        items = "\n".join(f'    "{k}": "{v}",' for k, v in sorted(mapping.items()))
        owners_block = "OWNERS: dict[str, str] = {\n" + items + "\n}"
    else:
        owners_block = "OWNERS: dict[str, str] = {}"

    current = OWNERS_PATH.read_text()
    if not _OWNERS_BLOCK_RE.search(current):
        raise RuntimeError("Could not locate OWNERS dict block in owners.py")
    return _OWNERS_BLOCK_RE.sub(owners_block, current, count=1)


def _shown_for(user: dict) -> str:
    profile = user.get("profile", {}) or {}
    return profile.get("display_name") or user.get("real_name") or user.get("name") or "?"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--apply",
        action="store_true",
        help="Write the merged mapping to owners.py. Default is dry-run.",
    )
    ap.add_argument(
        "--overwrite",
        action="store_true",
        help=(
            "Ignore existing OWNERS entries and rebuild from auto-match. "
            "Use only when you want to throw out manual ID overrides."
        ),
    )
    args = ap.parse_args()

    notion_token = os.environ.get("NOTION_INTEGRATION_TOKEN", "").strip()
    slack_token = os.environ.get("EXPERIMENT_BUD_SLACK_BOT_TOKEN", "").strip()
    missing = []
    if not notion_token:
        missing.append("NOTION_INTEGRATION_TOKEN")
    if not slack_token:
        missing.append("EXPERIMENT_BUD_SLACK_BOT_TOKEN")
    if missing:
        print(
            "FATAL: missing env var(s): " + ", ".join(missing) + ". Export them and re-run.",
            file=sys.stderr,
        )
        return 1

    existing = load_existing_owners()
    print(f"Loaded existing OWNERS: {len(existing)} entries.")

    print("Fetching Owner options from Notion...")
    labels = fetch_notion_owner_options(notion_token)
    print(f"  found {len(labels)}: {', '.join(labels)}")

    print("Fetching Slack workspace members...")
    users = fetch_slack_users(slack_token)
    print(f"  found {len(users)} active members")

    notion_set = set(labels)
    final: dict[str, str] = {}
    kept: list[tuple[str, str]] = []
    added: list[tuple[str, str, str]] = []  # label, sid, slack_shown
    dropped: list[str] = []
    unresolved: list[str] = []

    if args.overwrite:
        # Rebuild fully from auto-match; existing entries are ignored.
        for label in labels:
            u = match_label(label, users)
            if u is None:
                unresolved.append(label)
                continue
            final[label] = u["id"]
            added.append((label, u["id"], _shown_for(u)))
    else:
        # Merge: keep existing entries that are still in Notion; auto-fill
        # only labels that are not already in OWNERS.
        for label, sid in existing.items():
            if label in notion_set:
                final[label] = sid
                kept.append((label, sid))
            else:
                dropped.append(label)
        for label in labels:
            if label in final:
                continue
            u = match_label(label, users)
            if u is None:
                unresolved.append(label)
                continue
            final[label] = u["id"]
            added.append((label, u["id"], _shown_for(u)))

    print()
    if kept:
        print("Kept (manual / previously-set, label still in Notion):")
        for label, sid in kept:
            print(f"  {label!r:25} -> {sid}")
    if added:
        print("Added (auto-matched from Slack):")
        for label, sid, shown in added:
            print(f"  {label!r:25} -> {sid}  ({shown})")
    if dropped:
        print("Dropped (no longer an Owner option in Notion):")
        for label in dropped:
            print(f"  {label!r}")
    if unresolved:
        print(
            "Unmatched (Notion label with no Slack match — add to owners.py manually):",
            file=sys.stderr,
        )
        for label in unresolved:
            print(f"  {label!r}", file=sys.stderr)

    print(f"\nFinal OWNERS would have {len(final)} entries.")

    if args.apply:
        new_contents = render_owners_py(final)
        OWNERS_PATH.write_text(new_contents)
        print(f"Wrote {OWNERS_PATH}.")
    else:
        print("Dry run; pass --apply to rewrite owners.py.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
