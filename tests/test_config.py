import pytest

from ai_reviewer.config import CONFIG_FILE, Settings, load_config_text


def test_defaults_are_conservative():
    s = Settings()
    assert s.model == "claude-opus-5-5"
    assert s.min_confidence == 0.6
    assert s.max_comments == 15


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("AI_REVIEW_MIN_CONFIDENCE", "0.8")
    monkeypatch.setenv("AI_REVIEW_MAX_COMMENTS", "5")
    monkeypatch.setenv("AI_REVIEW_MIN_SEVERITY", "major")
    s = Settings.from_env()
    assert (s.min_confidence, s.max_comments, s.min_severity) == (0.8, 5, "major")


def test_repo_config_merges(tmp_path):
    (tmp_path / CONFIG_FILE).write_text(
        "[review]\nmin_confidence = 0.75\nmax_comments = 3\n"
        'instructions = "We use SQLAlchemy; never build SQL strings."\n'
        '[files]\nignore = ["migrations/*"]\n'
    )
    s = Settings().with_repo_config(tmp_path)
    assert s.min_confidence == 0.75 and s.max_comments == 3
    assert "SQLAlchemy" in s.instructions
    assert s.is_ignored("migrations/0001_init.py")
    assert s.is_ignored("poetry.lock")  # defaults are kept


def test_missing_repo_config_is_fine(tmp_path):
    assert Settings().with_repo_config(tmp_path) == Settings()
    assert Settings().with_repo_config(None) == Settings()


def test_invalid_toml():
    with pytest.raises(ValueError, match="Invalid"):
        load_config_text("[review\nmin_confidence = ")


def test_invalid_severity():
    with pytest.raises(ValueError):
        Settings().merge({"review": {"min_severity": "catastrophic"}})


@pytest.mark.parametrize(
    ("path", "ignored"),
    [
        ("package-lock.json", True),
        ("web/static/app.min.js", True),
        ("dist/bundle.js", True),
        ("src/app.py", False),
        ("api/users_pb2.py", True),
    ],
)
def test_is_ignored(path, ignored):
    assert Settings().is_ignored(path) is ignored


def test_example_config_is_valid():
    from pathlib import Path

    example = Path(__file__).parent.parent / "examples" / CONFIG_FILE
    s = Settings().merge(load_config_text(example.read_text(encoding="utf-8")))
    assert s.max_comments == 10
    assert s.is_ignored("shop/migrations/0002_price.py")
