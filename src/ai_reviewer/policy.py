"""Turns the agent's findings into a review we are willing to post.

Models sometimes cite a line that isn't in the diff, repeat themselves, or flag
things they aren't sure about. Every finding passes through these checks, and the
reason for each drop is kept so it can be shown in dry runs and evals.
"""

from __future__ import annotations

from .agent import ReviewRun
from .config import Settings
from .diff import FileDiff
from .models import SEVERITY_ORDER, Finding, InlineComment, PlannedReview

ICONS = {"critical": "🔴", "major": "🟠", "minor": "🟡"}
FOOTER = (
    "<sub>AI review by [ai-code-reviewer](https://github.com/Naingzwehtut/ai-code-reviewer). "
    "It can be wrong; use your judgment.</sub>"
)
COMMENT_MARKER = "<!-- ai-code-reviewer -->"


def format_comment(f: Finding) -> str:
    body = [
        COMMENT_MARKER,
        f"{ICONS[f.severity]} **{f.title}** · {f.severity} {f.category}",
        "",
        f.explanation.strip(),
    ]
    if f.suggestion is not None and "\n" not in f.suggestion.strip("\n"):
        body += ["", "```suggestion", f.suggestion.rstrip("\n"), "```"]
    elif f.suggestion:
        body += ["", "Suggested change:", "```", f.suggestion.rstrip("\n"), "```"]
    return "\n".join(body)


def _key(f: Finding) -> tuple[str, int, str]:
    return (f.path, f.line, f.title.strip().lower())


def plan_review(
    run: ReviewRun,
    files: list[FileDiff],
    settings: Settings,
    existing: set[tuple[str, int]] | None = None,
) -> PlannedReview:
    added = {f.path: f.added_lines for f in files}
    min_rank = SEVERITY_ORDER[settings.min_severity]
    existing = existing or set()
    kept: list[Finding] = []
    dropped: list[tuple[Finding, str]] = []
    seen: set[tuple[str, int, str]] = set()

    ordered = sorted(run.result.findings, key=lambda f: (SEVERITY_ORDER[f.severity], -f.confidence))
    for f in ordered:
        if f.path not in added:
            dropped.append((f, "file is not part of this change"))
        elif f.line not in added[f.path]:
            dropped.append((f, "line was not added or changed in this diff"))
        elif f.confidence < settings.min_confidence:
            dropped.append((f, f"confidence {f.confidence:.2f} below {settings.min_confidence}"))
        elif SEVERITY_ORDER[f.severity] > min_rank:
            dropped.append((f, f"severity below {settings.min_severity}"))
        elif settings.is_ignored(f.path):
            dropped.append((f, "file is ignored by configuration"))
        elif _key(f) in seen:
            dropped.append((f, "duplicate finding"))
        elif (f.path, f.line) in existing:
            dropped.append((f, "already commented on this line in an earlier review"))
        elif len(kept) >= settings.max_comments:
            dropped.append((f, f"over the limit of {settings.max_comments} comments"))
        else:
            kept.append(f)
            seen.add(_key(f))

    counts = {s: sum(1 for f in kept if f.severity == s) for s in ("critical", "major", "minor")}
    if kept:
        tally = ", ".join(f"{n} {s}" for s, n in counts.items() if n)
        headline = f"**AI review:** {len(kept)} issue(s) found ({tally})."
    else:
        headline = "**AI review:** no issues found. 👍"
    body_parts = [COMMENT_MARKER, headline, "", run.result.summary.strip()]
    if run.skipped_files:
        body_parts += ["", "Not reviewed (too large): " + ", ".join(run.skipped_files)]
    body_parts += ["", FOOTER]

    return PlannedReview(
        body="\n".join(body_parts),
        comments=[InlineComment(path=f.path, line=f.line, body=format_comment(f)) for f in kept],
        kept=kept,
        dropped=dropped,
    )
