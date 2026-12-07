"""Scoring for the bug benchmark: pure functions, tested offline.

A case expects zero or more bugs, each at a line in the changed file. A finding
"hits" an expected bug when it is in the same file, within `window` lines
(default 2) and of an accepted category. Clean cases expect no findings at all,
so anything reported there is a false positive.
"""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from pathlib import Path

from ai_reviewer.models import Finding

CASES_DIR = Path(__file__).parent / "cases"
DEFAULT_WINDOW = 2


def load_cases(directory: Path = CASES_DIR) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]


def make_diff(case: dict) -> str:
    """A git-style unified diff from the case's before/after contents."""
    path = case["path"]
    lines = difflib.unified_diff(
        case["before"].splitlines(keepends=True),
        case["after"].splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
        n=5,
    )
    return f"diff --git a/{path} b/{path}\n" + "".join(lines)


def write_checkout(case: dict, root: Path) -> None:
    """Materialise the post-change repository so the agent can read context."""
    files = {case["path"]: case["after"], **case.get("context", {})}
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def matches(finding: Finding, path: str, expected: dict) -> bool:
    window = expected.get("window", DEFAULT_WINDOW)
    return (
        finding.path == path
        and abs(finding.line - expected["line"]) <= window
        and finding.category in expected["category"]
    )


@dataclass
class CaseScore:
    case_id: str
    expected: int
    hits: int
    false_positives: list[Finding] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.hits == self.expected and not self.false_positives


def score_case(case: dict, findings: list[Finding]) -> CaseScore:
    """Each expected bug can be hit once; findings matching nothing are false positives.

    On buggy cases, extra findings that don't match are counted but not failed on
    unless they are major or critical: a minor nit next to a real bug is noise, a
    confident wrong claim is a mistake.
    """
    remaining = list(findings)
    hits = 0
    for exp in case["expect"]:
        hit = next((f for f in remaining if matches(f, case["path"], exp)), None)
        if hit is not None:
            remaining.remove(hit)
            hits += 1
    clean = not case["expect"]
    fps = [f for f in remaining if clean or f.severity != "minor"]
    return CaseScore(case["id"], len(case["expect"]), hits, fps)


@dataclass
class Summary:
    recall: float
    clean_pass_rate: float
    false_positives: int
    passed: int
    total: int


def summarize(cases: list[dict], scores: list[CaseScore]) -> Summary:
    expected = sum(s.expected for s in scores)
    hits = sum(s.hits for s in scores)
    clean = [s for c, s in zip(cases, scores, strict=True) if not c["expect"]]
    return Summary(
        recall=hits / expected if expected else 1.0,
        clean_pass_rate=(sum(not s.false_positives for s in clean) / len(clean)) if clean else 1.0,
        false_positives=sum(len(s.false_positives) for s in scores),
        passed=sum(s.passed for s in scores),
        total=len(scores),
    )
