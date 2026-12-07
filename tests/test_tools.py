import json

from ai_reviewer.repo import RepoBrowser
from ai_reviewer.tools import SUBMIT_REVIEW_SCHEMA, ToolBox, tool_definitions

from .fakes import FILES, finding, review_input


def test_tools_without_repo_only_offer_diff_and_submit():
    names = [t["name"] for t in tool_definitions(has_repo=False)]
    assert names == ["get_file_diff", "submit_review"]


def test_tools_with_repo():
    names = [t["name"] for t in tool_definitions(has_repo=True)]
    assert names == ["get_file_diff", "read_file", "search_code", "submit_review"]


def test_submit_schema_is_strict():
    submit = tool_definitions(False)[-1]
    assert submit["strict"] is True
    item = SUBMIT_REVIEW_SCHEMA["properties"]["findings"]["items"]
    assert set(item["required"]) == set(item["properties"])
    assert item["additionalProperties"] is False


def test_get_file_diff():
    box = ToolBox(FILES, None)
    out = box.run("get_file_diff", {"path": "app/orders.py"})
    assert "+ " in out.output["diff"]
    assert box.run("get_file_diff", {"path": "nope.py"}).is_error


def test_repo_tools_error_without_checkout():
    box = ToolBox(FILES, None)
    assert box.run("read_file", {"path": "app/orders.py"}).is_error
    assert box.run("search_code", {"pattern": "total"}).is_error


def test_repo_tools_with_checkout(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "orders.py").write_text("def total(items):\n    pass\n")
    box = ToolBox(FILES, RepoBrowser(tmp_path))
    assert box.run("search_code", {"pattern": "def total"}).output["matches"][0]["line"] == 1
    assert "def total" in box.run("read_file", {"path": "app/orders.py"}).output["content"]
    assert box.run("read_file", {"path": "../secret.txt"}).is_error


def test_submit_review_validates():
    box = ToolBox(FILES, None)
    assert not box.run("submit_review", review_input()).is_error
    assert not box.run("submit_review", review_input(findings=[])).is_error
    bad = review_input(findings=[finding(confidence=7)])
    assert box.run("submit_review", bad).is_error


def test_unknown_tool_and_json():
    box = ToolBox(FILES, None)
    assert box.run("approve_pr", {}).is_error
    out = box.run("get_file_diff", {"path": "app/orders.py"})
    assert json.loads(out.as_content())["diff"]
