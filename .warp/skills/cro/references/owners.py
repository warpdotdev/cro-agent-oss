"""Owner -> Slack ID and GitHub username lookup for CRO skills.

Single source of truth for resolving the Page Registry's `Owner` select label
to a Slack user ID (for @-mentions) and GitHub username (for PR reviewer
assignment).

Maintaining this file:
- The keys here MUST match the Owner select option labels in the Notion Page
  Registry exactly (case-sensitive, trimmed). When you add a new team member
  as a page owner, add them here AND add the matching select option in Notion.
- Slack user IDs look like `U0000000001`. Find them via Slack profile -> "..."
  menu -> "Copy member ID".
- GitHub usernames are the login handle (e.g. `alex-example`). Find them at
  https://github.com/orgs/your-org/people.
- If a page has no Owner, or the label is not in this mapping, agents skip
  the @-mention / reviewer assignment rather than guessing or defaulting.

Usage from a CRO skill (CLI):
    python3 .warp/skills/cro/references/owners.py "Alex"
    # -> <@U0000000001>
    python3 .warp/skills/cro/references/owners.py --github "Sam"
    # -> sam-example
    python3 .warp/skills/cro/references/owners.py ""
    # -> (empty stdout, exit 0)

Usage from Python:
    from owners import slack_mention, slack_id, github_username
    slack_mention("Alex")         # -> "<@U0000000001>"
    slack_mention(None)           # -> ""
    github_username("Sam")        # -> "sam-example"
    github_username("Unknown")    # -> None
"""

from __future__ import annotations

import sys

# Owner select label (in Notion Page Registry) -> Slack user ID.
# Keep alphabetical for easy diffs. To refresh from Notion + Slack, run:
#     python3 .warp/skills/cro/references/seed_owners.py --apply
# Names that exist as a Notion Owner option but have no Slack ID yet should
# be left out of this dict — the helpers will then return an empty mention,
# which is the documented "no @-mention" behavior.
#
# The entries below are placeholders. Replace them with your team's real Owner
# labels and IDs (or regenerate the mapping with seed_owners.py).
OWNERS: dict[str, str] = {
    "Alex": "U0000000001",
    "Sam": "U0000000002",
}

# Owner select label -> GitHub username (for PR reviewer assignment).
# Keep alphabetical. Same maintenance rules as OWNERS above.
# Names with no GitHub account should be left out (reviewer step is skipped).
GITHUB_USERS: dict[str, str] = {
    "Alex": "alex-example",
    "Sam": "sam-example",
}


def slack_id(owner_label: str | None) -> str | None:
    """Return the Slack user ID for a given Owner label, or None if unmapped/empty."""
    if not owner_label:
        return None
    return OWNERS.get(owner_label.strip())


def github_username(owner_label: str | None) -> str | None:
    """Return the GitHub username for a given Owner label, or None if unmapped/empty."""
    if not owner_label:
        return None
    return GITHUB_USERS.get(owner_label.strip())


def slack_mention(owner_label: str | None) -> str:
    """Return `<@U...>` mention string, or empty string if unmapped/empty.

    The empty-string return is intentional: callers can interpolate the result
    directly into a Slack message template, and an empty Owner just produces
    a post with no @-mention (per the canonical lookup rules in config.md).
    """
    sid = slack_id(owner_label)
    return f"<@{sid}>" if sid else ""


def main() -> int:
    # --github flag: print GitHub username instead of Slack mention
    if len(sys.argv) > 1 and sys.argv[1] == "--github":
        label = sys.argv[2] if len(sys.argv) > 2 else ""
        gh = github_username(label)
        if gh:
            print(gh)
        return 0
    label = sys.argv[1] if len(sys.argv) > 1 else ""
    print(slack_mention(label))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
