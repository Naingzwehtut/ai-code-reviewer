from ai_reviewer import cli
from ai_reviewer.config import Settings
from ai_reviewer.runner import review_diff

from .fakes import DIFF, FakeClient, finding, response, review_input, tool_use


def fake_review(findings):
    def _review(diff, settings, repo_root=None, client=None, existing=None):
        fake = FakeClient([response([tool_use("1", "submit_review", review_input(findings))])])
        return review_diff(diff, settings, None, fake)

    return _review


def test_diff_file_review_and_fail_on(tmp_path, monkeypatch, capsys):
    patch = tmp_path / "change.diff"
    patch.write_text(DIFF)
    monkeypatch.setattr(cli, "review_diff", fake_review([finding(severity="critical")]))
    code = cli.main(["--diff-file", str(patch), "--fail-on", "major"])
    assert code == 1
    assert "app/orders.py:7" in capsys.readouterr().out


def test_fail_on_not_triggered(tmp_path, monkeypatch):
    patch = tmp_path / "change.diff"
    patch.write_text(DIFF)
    monkeypatch.setattr(cli, "review_diff", fake_review([finding(severity="minor")]))
    assert cli.main(["--diff-file", str(patch), "--fail-on", "major"]) == 0


def test_json_output(tmp_path, monkeypatch, capsys):
    patch = tmp_path / "change.diff"
    patch.write_text(DIFF)
    monkeypatch.setattr(cli, "review_diff", fake_review([]))
    assert cli.main(["local", "--diff-file", str(patch), "--json"]) == 0
    assert '"findings": []' in capsys.readouterr().out


def test_empty_diff(tmp_path, capsys):
    patch = tmp_path / "empty.diff"
    patch.write_text("")
    assert cli.main(["--diff-file", str(patch)]) == 0
    assert "No changes" in capsys.readouterr().out


def test_pr_requires_token(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert cli.main(["pr", "o/r", "1"]) == 2


def test_min_severity_flag(tmp_path, monkeypatch):
    seen = {}

    def capture(diff, settings, repo_root=None, client=None, existing=None):
        seen["settings"] = settings
        return fake_review([])(diff, settings)

    patch = tmp_path / "c.diff"
    patch.write_text(DIFF)
    monkeypatch.setattr(cli, "review_diff", capture)
    cli.main(["--diff-file", str(patch), "--min-severity", "major"])
    assert seen["settings"].min_severity == "major"
    assert isinstance(seen["settings"], Settings)
