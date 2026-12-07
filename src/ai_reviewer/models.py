"""Shared data shapes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "major", "minor"]
Category = Literal["bug", "security", "performance", "reliability", "maintainability"]

SEVERITY_NAMES: list[str] = ["critical", "major", "minor"]  # most severe first
SEVERITY_ORDER: dict[str, int] = {name: i for i, name in enumerate(SEVERITY_NAMES)}


class Finding(BaseModel):
    path: str
    line: int
    severity: Severity
    category: Category
    title: str
    explanation: str
    suggestion: str | None = None  # replacement code for `line`, if a one-line fix exists
    confidence: float = Field(ge=0, le=1)


class ReviewResult(BaseModel):
    """What the agent submits through submit_review."""

    summary: str
    findings: list[Finding]


class InlineComment(BaseModel):
    path: str
    line: int
    body: str


class PlannedReview(BaseModel):
    """What will actually be posted, after policy checks."""

    body: str
    comments: list[InlineComment]
    kept: list[Finding]
    dropped: list[tuple[Finding, str]] = []
