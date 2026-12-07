import json
import subprocess

import httpx
import pytest

from ai_reviewer.config import Settings
from ai_reviewer.github import GitHubClient
from ai_reviewer.policy import COMMENT_MARKER
from ai_reviewer.render import to_json, to_markdown, to_terminal
from ai_reviewer.runner import local_diff, review_diff, review_pull_request

from .fakes import DIFF, FakeClient, finding, response, review_input, tool_use


def agent_client(findings=None):
    return FakeClient([response([tool_use("1", "submit_review", review_input(findings))])])


def fake_github(existing_comments=()):
    posts = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST":
            posts.append((path, json.loads(request.content)))
            return httpx.Response(200, json={"id": 1})
        if path.endswith("/pulls/7/comments"):
            page = int(request.url.params.get("page", 1))
            return httpx.Response(200, json=list(existing_comments) if page == 1 else [])
        if path.endswith("/pulls/7"):
            if request.headers.get("accept") == "application/vnd.github.diff":
                return httpx.Response(200, text=DIFF)
            return httpx.Response(200, json={"head": {"sha": "abc123"}})
        return httpx.Response(404)

    http = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(handler))
    return GitHubClient("o/r", "t", client=http), posts


def test_repo_name_validated():
    with pytest.raises(ValueError):
        GitHubClient("noslash", "t")


def test_dry_run_posts_nothing():
    gh, posts = fake_github()
    out = review_pull_request(gh, 7, Settings(), client=agent_client())
    assert not out.posted and posts == []
    assert len(out.plan.comments) == 1


def test_post_review_is_comment_only_with_inline_comments():
    gh, posts = fake_github()
    review_pull_request(gh, 7, Settings(), post=True, client=agent_client())
    path, payload = posts[0]
    assert path == "/repos/o/r/pulls/7/reviews"
    assert payload["event"] == "COMMENT"
    assert payload["commit_id"] == "abc123"
    assert payload["comments"][0] == {
        "path": "app/orders.py",
        "line": 7,
        "side": "RIGHT",
        "body": payload["comments"][0]["body"],
    }


def test_rerun_skips_lines_already_commented():
    previous = [{"path": "app/orders.py", "line": 7, "body": COMMENT_MARKER + " old"}]
    gh, _ = fake_github(previous)
    out = review_pull_request(gh, 7, Settings(), client=agent_client())
    assert out.plan.comments == []


def test_renderers():
    out = review_diff(DIFF, Settings(), client=agent_client([finding(), finding(line=1)]))
    term = to_terminal(out, show_dropped=True)
    assert "app/orders.py:7" in term and "Filtered out" in term
    md = to_markdown(out)
    assert "| major | `app/orders.py:7` |" in md and "filtered by policy" in md
    data = json.loads(to_json(out))
    assert data["findings"][0]["line"] == 7
    assert data["dropped"][0]["reason"].startswith("line was not added")


def test_local_diff(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (tmp_path / "a.py").write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "init")
    (tmp_path / "a.py").write_text("x = 2\n")
    assert "+x = 2" in local_diff(tmp_path)


def test_local_diff_outside_repo(tmp_path):
    with pytest.raises(RuntimeError):
        local_diff(tmp_path / "missing")
