import pytest

from ai_reviewer.repo import RepoAccessError, RepoBrowser


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "db.py").write_text("def query(sql):\n    return run(sql)\n")
    (tmp_path / "app" / "views.py").write_text("from app.db import query\nquery('x')\n")
    (tmp_path / ".env").write_text("API_KEY=sk-fixture")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "lib.js").write_text("query()")
    return RepoBrowser(tmp_path)


def test_search_finds_callers_and_skips_vendor_and_secrets(repo):
    paths = {h["path"] for h in repo.search("query")}
    assert paths == {"app/db.py", "app/views.py"}
    assert repo.search("API_KEY") == []


def test_read_file_with_range(repo):
    out = repo.read_file("app/db.py", 2, 2)
    assert out["content"].strip() == "2      return run(sql)"
    assert out["total_lines"] == 2


@pytest.mark.parametrize("path", ["../outside.py", "app/../../x.py", ".env"])
def test_blocked_paths(repo, path):
    with pytest.raises(RepoAccessError):
        repo.read_file(path)


def test_short_pattern_rejected(repo):
    with pytest.raises(RepoAccessError):
        repo.search("q")


def test_large_file_rejected(tmp_path):
    (tmp_path / "big.py").write_text("x = 1\n" * 1000)
    with pytest.raises(RepoAccessError, match="too large"):
        RepoBrowser(tmp_path, max_file_bytes=100).read_file("big.py")
