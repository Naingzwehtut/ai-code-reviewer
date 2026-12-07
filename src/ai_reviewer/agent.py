"""The review agent: Claude reads the diff, gathers context, submits findings."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import anthropic

from .config import Settings
from .diff import FileDiff, render_diff
from .models import ReviewResult
from .prompts import SYSTEM_PROMPT, build_user_message
from .repo import RepoBrowser
from .tools import ToolBox, tool_definitions

NUDGE = "Please finish by calling submit_review (an empty findings list is fine)."


class ReviewError(RuntimeError):
    """The agent could not produce a review."""


class MissingCredentialsError(ReviewError):
    """No Claude credentials were found."""


@dataclass
class TraceStep:
    tool: str
    input: dict[str, Any]
    is_error: bool


@dataclass
class ReviewRun:
    result: ReviewResult
    trace: list[TraceStep] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class ReviewAgent:
    def __init__(
        self,
        repo: RepoBrowser | None = None,
        client: Any | None = None,
        settings: Settings | None = None,
    ):
        self.repo = repo
        self.settings = settings or Settings.from_env()
        self.client = client or anthropic.Anthropic()
        self._tools = tool_definitions(has_repo=repo is not None)

    def _call(self, messages: list[Any]) -> Any:
        try:
            # Streaming keeps long reviews (large max_tokens) clear of HTTP timeouts.
            with self.client.beta.messages.stream(
                model=self.settings.model,
                max_tokens=self.settings.max_tokens,
                system=[
                    {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
                ],
                tools=self._tools,
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={"effort": self.settings.effort},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                return stream.get_final_message()
        except TypeError as e:
            # The SDK raises TypeError when it cannot find any credentials.
            if "authentication" in str(e).lower():
                raise MissingCredentialsError(str(e)) from e
            raise

    def review(self, files: list[FileDiff]) -> ReviewRun:
        reviewable = [f for f in files if not self.settings.is_ignored(f.path) and not f.binary]
        reviewable = [f for f in reviewable if f.status != "deleted"]
        if not reviewable:
            return ReviewRun(result=ReviewResult(summary="No reviewable changes.", findings=[]))

        diff_text, skipped = render_diff(reviewable, self.settings.max_diff_chars)
        toolbox = ToolBox(reviewable, self.repo)
        messages: list[Any] = [
            {
                "role": "user",
                "content": build_user_message(diff_text, skipped, self.settings.instructions),
            }
        ]
        trace: list[TraceStep] = []
        usage = [0, 0]
        nudged = False

        for _ in range(self.settings.max_turns):
            response = self._call(messages)
            usage[0] += response.usage.input_tokens
            usage[1] += response.usage.output_tokens

            if response.stop_reason == "refusal":
                raise ReviewError("The model declined to review this change.")
            if response.stop_reason == "max_tokens":
                raise ReviewError("The model ran out of output tokens.")
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "pause_turn":
                continue

            tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                if nudged:
                    raise ReviewError("The model finished without calling submit_review.")
                nudged = True
                messages.append({"role": "user", "content": NUDGE})
                continue

            results = []
            for block in tool_uses:
                outcome = toolbox.run(block.name, dict(block.input or {}))
                trace.append(TraceStep(block.name, outcome.input, outcome.is_error))
                if block.name == "submit_review" and not outcome.is_error:
                    return ReviewRun(
                        result=ReviewResult.model_validate(outcome.input),
                        trace=trace,
                        skipped_files=skipped,
                        input_tokens=usage[0],
                        output_tokens=usage[1],
                    )
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": outcome.as_content(),
                        "is_error": outcome.is_error,
                    }
                )
            messages.append({"role": "user", "content": results})

        raise ReviewError(f"No review after {self.settings.max_turns} turns.")
