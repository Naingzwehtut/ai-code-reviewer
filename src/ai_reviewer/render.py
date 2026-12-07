"""Human-readable output for terminals and job summaries, plus JSON."""

from __future__ import annotations

import json

from .runner import ReviewOutcome

ICONS = {"critical": "✗", "major": "!", "minor": "·"}


def to_terminal(outcome: ReviewOutcome, show_dropped: bool = False) -> str:
    plan, run = outcome.plan, outcome.run
    lines = [run.result.summary.strip(), ""]
    if not plan.kept:
        lines.append("No issues found.")
    for f in plan.kept:
        lines.append(
            f"{ICONS[f.severity]} {f.path}:{f.line}  [{f.severity} {f.category}] {f.title}"
        )
        lines.append(f"    {f.explanation.strip()}")
        if f.suggestion:
            lines.append(
                "    suggestion: " + f.suggestion.strip().replace("\n", "\n                ")
            )
    if show_dropped and plan.dropped:
        lines += ["", "Filtered out:"]
        lines += [f"  - {f.path}:{f.line} {f.title} ({why})" for f, why in plan.dropped]
    steps = " → ".join(s.tool for s in run.trace) or "none"
    lines += ["", f"steps: {steps} | tokens: {run.input_tokens} in / {run.output_tokens} out"]
    return "\n".join(lines)


def to_markdown(outcome: ReviewOutcome) -> str:
    plan, run = outcome.plan, outcome.run
    out = ["## AI review", "", run.result.summary.strip(), ""]
    if plan.kept:
        out += ["| Severity | Location | Issue |", "|---|---|---|"]
        out += [f"| {f.severity} | `{f.path}:{f.line}` | {f.title} |" for f in plan.kept]
    else:
        out.append("No issues found.")
    if plan.dropped:
        out += [
            "",
            f"<details><summary>{len(plan.dropped)} finding(s) filtered by policy</summary>",
            "",
        ]
        out += [f"- `{f.path}:{f.line}` {f.title}: {why}" for f, why in plan.dropped]
        out += ["", "</details>"]
    out += [
        "",
        f"Tokens: {run.input_tokens} in / {run.output_tokens} out. "
        f"Posted: {'yes' if outcome.posted else 'no'}.",
    ]
    return "\n".join(out)


def to_json(outcome: ReviewOutcome) -> str:
    return json.dumps(
        {
            "summary": outcome.run.result.summary,
            "findings": [f.model_dump() for f in outcome.plan.kept],
            "dropped": [{**f.model_dump(), "reason": why} for f, why in outcome.plan.dropped],
            "usage": {
                "input_tokens": outcome.run.input_tokens,
                "output_tokens": outcome.run.output_tokens,
            },
        },
        indent=2,
        ensure_ascii=False,
    )
