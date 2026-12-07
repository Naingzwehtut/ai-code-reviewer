"""Minimal GitHub REST client for pull request reviews."""

from __future__ import annotations

from typing import Any

import httpx

from .models import PlannedReview
from .policy import COMMENT_MARKER

API = "https://api.github.com"


class GitHubClient:
    def __init__(self, repo: str, token: str, client: httpx.Client | None = None):
        if "/" not in repo:
            raise ValueError("repo must look like 'owner/name'")
        self.repo = repo
        self._http = client or httpx.Client(
            base_url=API,
            timeout=60,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )

    def get_pull(self, number: int) -> dict[str, Any]:
        r = self._http.get(f"/repos/{self.repo}/pulls/{number}")
        r.raise_for_status()
        return r.json()

    def get_diff(self, number: int) -> str:
        r = self._http.get(
            f"/repos/{self.repo}/pulls/{number}",
            headers={"Accept": "application/vnd.github.diff"},
        )
        r.raise_for_status()
        return r.text

    def existing_bot_comments(self, number: int) -> set[tuple[str, int]]:
        """Lines this tool already commented on, so re-runs don't repeat themselves."""
        seen: set[tuple[str, int]] = set()
        page = 1
        while True:
            r = self._http.get(
                f"/repos/{self.repo}/pulls/{number}/comments",
                params={"per_page": 100, "page": page},
            )
            r.raise_for_status()
            batch = r.json()
            if not batch:
                return seen
            for c in batch:
                if COMMENT_MARKER in (c.get("body") or "") and c.get("line"):
                    seen.add((c["path"], c["line"]))
            page += 1

    def post_review(self, number: int, commit_id: str, plan: PlannedReview) -> dict[str, Any]:
        # Always "COMMENT": the bot never approves or blocks a merge.
        payload = {
            "commit_id": commit_id,
            "event": "COMMENT",
            "body": plan.body,
            "comments": [
                {"path": c.path, "line": c.line, "side": "RIGHT", "body": c.body}
                for c in plan.comments
            ],
        }
        r = self._http.post(f"/repos/{self.repo}/pulls/{number}/reviews", json=payload)
        r.raise_for_status()
        return r.json()
