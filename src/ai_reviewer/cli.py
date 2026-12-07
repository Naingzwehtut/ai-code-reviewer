"""Command line interface.

ai-review                      review uncommitted changes against HEAD
ai-review --base main          review your branch against main
ai-review --staged             review staged changes (good as a pre-commit check)
ai-review --diff-file x.diff   review a saved diff
ai-review pr owner/repo 42     review a pull request (add --post to comment)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .agent import MissingCredentialsError, ReviewError
from .config import Settings
from .github import GitHubClient
from .models import SEVERITY_NAMES as SEVERITY_ORDER_NAMES
from .render import to_json, to_terminal
from .runner import local_diff, review_diff, review_pull_request


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument("--show-filtered", action="store_true", help="show findings dropped by policy")
    p.add_argument("--min-severity", choices=SEVERITY_ORDER_NAMES)
    p.add_argument(
        "--fail-on",
        choices=SEVERITY_ORDER_NAMES,
        help="exit 1 if a finding of this severity or worse remains",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-review", description="AI code review with Claude.")
    sub = parser.add_subparsers(dest="command")

    local = sub.add_parser("local", help="review a local git diff (default)")
    local.add_argument("--base", default="HEAD")
    local.add_argument("--staged", action="store_true")
    local.add_argument("--diff-file", type=Path)
    local.add_argument("--repo", type=Path, default=Path("."))
    _common(local)

    pr = sub.add_parser("pr", help="review a GitHub pull request")
    pr.add_argument("repo_name", metavar="owner/repo")
    pr.add_argument("number", type=int)
    pr.add_argument("--repo", type=Path, help="local checkout for extra context")
    pr.add_argument("--post", action="store_true", help="post the review on GitHub")
    _common(pr)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in {"local", "pr", "-h", "--help"}:
        argv = ["local", *argv]
    args = build_parser().parse_args(argv)

    settings = Settings.from_env()
    if args.min_severity:
        settings = settings.merge({"review": {"min_severity": args.min_severity}})

    try:
        if args.command == "pr":
            token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
            if not token:
                print("Set GITHUB_TOKEN (for example: export GITHUB_TOKEN=$(gh auth token)).")
                return 2
            outcome = review_pull_request(
                GitHubClient(args.repo_name, token), args.number, settings, args.repo, args.post
            )
        else:
            if args.diff_file:
                diff = args.diff_file.read_text(encoding="utf-8")
            else:
                diff = local_diff(args.repo, args.base, args.staged)
            if not diff.strip():
                print("No changes to review.")
                return 0
            outcome = review_diff(diff, settings, args.repo)
    except MissingCredentialsError:
        print("No Claude credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY.")
        return 2
    except (ReviewError, RuntimeError, ValueError) as e:
        print(f"Review failed: {e}")
        return 1

    print(to_json(outcome) if args.json else to_terminal(outcome, args.show_filtered))
    if args.fail_on:
        limit = SEVERITY_ORDER_NAMES.index(args.fail_on)
        if any(SEVERITY_ORDER_NAMES.index(f.severity) <= limit for f in outcome.plan.kept):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
