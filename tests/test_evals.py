"""Offline checks on the benchmark itself and its scoring (no API calls)."""

import pytest

from ai_reviewer.diff import parse_diff
from ai_reviewer.models import Finding
from evals.scoring import load_cases, make_diff, score_case, summarize, write_checkout

from .fakes import finding

CASES = load_cases()


def f(**kw) -> Finding:
    return Finding(**finding(**kw))


def test_benchmark_has_buggy_and_clean_cases():
    assert len(CASES) >= 10
    assert any(not c["expect"] for c in CASES)
    assert len({c["id"] for c in CASES}) == len(CASES)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_every_expected_bug_is_on_an_added_line(case):
    (fd,) = parse_diff(make_diff(case))
    assert fd.path == case["path"]
    for exp in case["expect"]:
        assert exp["line"] in fd.added_lines, "the reviewer may only comment on added lines"


def test_write_checkout(tmp_path):
    case = next(c for c in CASES if c.get("context"))
    write_checkout(case, tmp_path)
    assert (tmp_path / case["path"]).read_text() == case["after"]
    for rel in case["context"]:
        assert (tmp_path / rel).is_file()


CASE = {"id": "x", "path": "app/orders.py", "expect": [{"line": 7, "category": ["bug"]}]}
CLEAN = {"id": "c", "path": "app/orders.py", "expect": []}


def test_hit_within_window():
    s = score_case(CASE, [f(line=9)])
    assert s.hits == 1 and s.passed


def test_miss_outside_window_or_wrong_category():
    assert score_case(CASE, [f(line=10)]).hits == 0
    assert score_case(CASE, [f(category="performance")]).hits == 0


def test_one_finding_cannot_hit_twice():
    two = {**CASE, "expect": [{"line": 7, "category": ["bug"]}] * 2}
    assert score_case(two, [f()]).hits == 1


def test_minor_extras_on_buggy_case_are_tolerated():
    s = score_case(CASE, [f(), f(line=1, severity="minor", title="nit")])
    assert s.passed
    s = score_case(CASE, [f(), f(line=1, severity="major", title="wrong")])
    assert not s.passed and len(s.false_positives) == 1


def test_any_finding_on_clean_case_is_false_positive():
    assert score_case(CLEAN, []).passed
    assert not score_case(CLEAN, [f(severity="minor")]).passed


def test_summary():
    scores = [score_case(CASE, [f()]), score_case(CASE, []), score_case(CLEAN, [f()])]
    s = summarize([CASE, CASE, CLEAN], scores)
    assert s.recall == 0.5
    assert s.clean_pass_rate == 0.0
    assert (s.passed, s.total, s.false_positives) == (1, 3, 1)
