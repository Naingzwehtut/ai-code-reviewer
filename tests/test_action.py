import json

import pytest

from ai_reviewer import action


@pytest.fixture
def event(tmp_path, monkeypatch):
    def _write(payload):
        path = tmp_path / "event.json"
        path.write_text(json.dumps(payload))
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
        monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
        monkeypatch.setenv("GITHUB_TOKEN", "t")

    return _write


def test_missing_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    assert action.main() == 2


def test_non_pr_event_is_a_no_op(event):
    event({"issue": {"number": 1}})
    assert action.main() == 0


def test_draft_is_skipped(event, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    event({"pull_request": {"number": 1, "draft": True}})
    assert action.main() == 0


def test_missing_key_skips_with_warning(event, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    event({"pull_request": {"number": 1, "draft": False}})
    assert action.main() == 0
    assert "::warning::" in capsys.readouterr().out
