"""GitHub Action entry point (see action.yml). Runs on pull_request events."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .agent import MissingCredentialsError, ReviewError
from .config import Settings
from .github import GitHubClient
from .models import SEVERITY_NAMES
from .render import to_markdown
from .runner import review_pull_request


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name, "")
    return default if not value else value.strip().lower() in {"1", "true", "yes", "on"}


def main() -> int:
    event_path = os.getenv("GITHUB_EVENT_PATH")
    repo = os.getenv("GITHUB_REPOSITORY")
    token = os.getenv("GITHUB_TOKEN")
    if not (event_path and repo and token):
        print("Missing GITHUB_EVENT_PATH, GITHUB_REPOSITORY or GITHUB_TOKEN.", file=sys.stderr)
        return 2

    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    pr = event.get("pull_request")
    if not pr:
        print("Not a pull_request event; nothing to review.")
        return 0
    if pr.get("draft") and not _env_bool("AI_REVIEW_REVIEW_DRAFTS", False):
        print("Draft pull request; skipping (set review-drafts: true to change).")
        return 0
    if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
        # Common on pull requests from forks, where secrets are not available.
        print("::warning::No ANTHROPIC_API_KEY available; skipping AI review.")
        return 0

    settings = Settings.from_env()
    try:
        outcome = review_pull_request(
            GitHubClient(repo, token),
            pr["number"],
            settings,
            repo_root=Path(os.getenv("GITHUB_WORKSPACE", ".")),
            post=_env_bool("AI_REVIEW_POST", True),
        )
    except MissingCredentialsError:
        print("::error::Claude credentials were rejected or missing.")
        return 1
    except ReviewError as e:
        print(f"::error::Review failed: {e}")
        return 1

    report = to_markdown(outcome)
    print(report)
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write(report + "\n")

    fail_on = os.getenv("AI_REVIEW_FAIL_ON", "").strip()
    if fail_on in SEVERITY_NAMES:
        limit = SEVERITY_NAMES.index(fail_on)
        if any(SEVERITY_NAMES.index(f.severity) <= limit for f in outcome.plan.kept):
            print(f"::error::Found {fail_on} or worse issues.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
