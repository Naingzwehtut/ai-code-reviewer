"""High-level entry points: review a local git diff or a GitHub pull request."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .agent import ReviewAgent, ReviewRun
from .config import Settings
from .diff import FileDiff, parse_diff
from .github import GitHubClient
from .models import PlannedReview
from .policy import plan_review
from .repo import RepoBrowser


@dataclass
class ReviewOutcome:
    files: list[FileDiff]
    run: ReviewRun
    plan: PlannedReview
    posted: bool = False


def local_diff(repo_root: Path, base: str = "HEAD", staged: bool = False) -> str:
    """Diff of the working tree against `base` (or the staged changes)."""
    args = ["git", "-C", str(repo_root), "diff", "--no-color", "--no-ext-diff", "-U5"]
    args += ["--cached"] if staged else [base]
    done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or "git diff failed")
    return done.stdout


def review_diff(
    diff_text: str,
    settings: Settings,
    repo_root: Path | None = None,
    client: object | None = None,
    existing: set[tuple[str, int]] | None = None,
) -> ReviewOutcome:
    settings = settings.with_repo_config(repo_root)
    files = parse_diff(diff_text)
    repo = RepoBrowser(repo_root) if repo_root and repo_root.is_dir() else None
    run = ReviewAgent(repo=repo, client=client, settings=settings).review(files)
    return ReviewOutcome(files, run, plan_review(run, files, settings, existing))


def review_pull_request(
    gh: GitHubClient,
    number: int,
    settings: Settings,
    repo_root: Path | None = None,
    post: bool = False,
    client: object | None = None,
) -> ReviewOutcome:
    pull = gh.get_pull(number)
    existing = gh.existing_bot_comments(number)
    outcome = review_diff(gh.get_diff(number), settings, repo_root, client, existing)
    if post:
        gh.post_review(number, pull["head"]["sha"], outcome.plan)
        outcome.posted = True
    return outcome
