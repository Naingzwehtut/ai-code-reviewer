import pytest

from ai_reviewer.agent import MissingCredentialsError, ReviewAgent, ReviewError
from ai_reviewer.config import Settings

from .fakes import FILES, FakeClient, response, review_input, text, tool_use


def make(responses, **settings):
    fake = FakeClient(responses)
    return ReviewAgent(client=fake, settings=Settings(**settings)), fake


def test_review_loop_returns_findings_and_trace():
    a, fake = make(
        [
            response([tool_use("1", "get_file_diff", {"path": "app/orders.py"})]),
            response([text("Found one."), tool_use("2", "submit_review", review_input())]),
        ]
    )
    run = a.review(FILES)
    assert run.result.findings[0].line == 7
    assert [s.tool for s in run.trace] == ["get_file_diff", "submit_review"]
    assert run.input_tokens == 400

    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    prompt = call["messages"][0]["content"]
    assert "<diff>" in prompt
    assert "package-lock.json" not in prompt  # ignored by default


def test_project_instructions_are_included():
    a, fake = make(
        [response([tool_use("1", "submit_review", review_input([]))])],
        instructions="Money is always Decimal, never float.",
    )
    a.review(FILES)
    assert "Decimal" in fake.calls[0]["messages"][0]["content"]


def test_nothing_reviewable_skips_the_model():
    a, fake = make([])
    lock_only = [f for f in FILES if f.path == "package-lock.json"]
    run = a.review(lock_only)
    assert run.result.findings == [] and fake.calls == []


def test_invalid_submission_gets_error_then_recovers():
    bad = review_input()
    bad["findings"][0]["severity"] = "apocalyptic"
    a, fake = make(
        [
            response([tool_use("1", "submit_review", bad)]),
            response([tool_use("2", "submit_review", review_input([]))]),
        ]
    )
    assert a.review(FILES).result.findings == []
    assert fake.calls[1]["messages"][-1]["content"][0]["is_error"] is True


def test_nudge_then_fail():
    a, _ = make([response([text("LGTM")], "end_turn")] * 2)
    with pytest.raises(ReviewError, match="without calling"):
        a.review(FILES)


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_bad_stop_reasons(stop):
    a, _ = make([response([], stop)])
    with pytest.raises(ReviewError):
        a.review(FILES)


def test_turn_limit():
    loop = [
        response([tool_use(str(i), "get_file_diff", {"path": "app/orders.py"})]) for i in range(2)
    ]
    a, _ = make(loop, max_turns=2)
    with pytest.raises(ReviewError, match="turns"):
        a.review(FILES)


def test_missing_credentials():
    a, _ = make([TypeError("Could not resolve authentication method")])
    with pytest.raises(MissingCredentialsError):
        a.review(FILES)
