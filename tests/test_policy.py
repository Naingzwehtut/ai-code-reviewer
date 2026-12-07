from ai_reviewer.agent import ReviewRun
from ai_reviewer.config import Settings
from ai_reviewer.models import Finding, ReviewResult
from ai_reviewer.policy import COMMENT_MARKER, format_comment, plan_review

from .fakes import FILES, finding


def run_with(*findings, skipped=None):
    result = ReviewResult(summary="Summary.", findings=[Finding(**f) for f in findings])
    return ReviewRun(result=result, skipped_files=skipped or [])


def reasons(plan):
    return [r for _, r in plan.dropped]


def test_valid_finding_becomes_inline_comment():
    plan = plan_review(run_with(finding()), FILES, Settings())
    assert [(c.path, c.line) for c in plan.comments] == [("app/orders.py", 7)]
    assert "1 issue(s) found (1 major)" in plan.body


def test_line_not_in_diff_is_dropped():
    plan = plan_review(run_with(finding(line=1)), FILES, Settings())  # context line
    assert plan.comments == []
    assert "line was not added or changed in this diff" in reasons(plan)


def test_unknown_file_is_dropped():
    plan = plan_review(run_with(finding(path="app/other.py")), FILES, Settings())
    assert reasons(plan) == ["file is not part of this change"]


def test_low_confidence_dropped():
    plan = plan_review(run_with(finding(confidence=0.3)), FILES, Settings())
    assert plan.comments == [] and "below 0.6" in reasons(plan)[0]


def test_min_severity():
    plan = plan_review(run_with(finding(severity="minor")), FILES, Settings(min_severity="major"))
    assert reasons(plan) == ["severity below major"]


def test_duplicates_and_existing_comments():
    plan = plan_review(run_with(finding(), finding()), FILES, Settings())
    assert len(plan.comments) == 1 and "duplicate finding" in reasons(plan)
    plan = plan_review(run_with(finding()), FILES, Settings(), existing={("app/orders.py", 7)})
    assert plan.comments == []


def test_max_comments_keeps_most_severe():
    f1 = finding(line=2, severity="minor", title="a")
    f2 = finding(line=3, severity="critical", title="b", category="security")
    plan = plan_review(run_with(f1, f2), FILES, Settings(max_comments=1))
    assert [f.severity for f in plan.kept] == ["critical"]


def test_no_findings_body():
    plan = plan_review(run_with(), FILES, Settings())
    assert "no issues found" in plan.body
    assert plan.body.startswith(COMMENT_MARKER)


def test_skipped_files_are_reported():
    plan = plan_review(run_with(skipped=["huge.py"]), FILES, Settings())
    assert "huge.py" in plan.body


def test_one_line_suggestion_uses_github_suggestion_block():
    body = format_comment(Finding(**finding()))
    assert "```suggestion\n    return total(items) / max(len(items), 1)\n```" in body
    assert "🟠" in body


def test_multi_line_suggestion_is_plain_code():
    body = format_comment(Finding(**finding(suggestion="a = 1\nb = 2")))
    assert "```suggestion" not in body and "Suggested change:" in body


def test_no_suggestion():
    assert "```" not in format_comment(Finding(**finding(suggestion=None)))
