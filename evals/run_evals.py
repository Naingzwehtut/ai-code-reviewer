"""Run the bug benchmark against the live model.

    python -m evals.run_evals                 # all cases
    python -m evals.run_evals --case sql-injection --verbose
    python -m evals.run_evals --json results.json

Needs ANTHROPIC_API_KEY. Each case is reviewed exactly as a pull request would
be: the diff goes through the agent and then the policy layer, so the numbers
reflect what would actually be posted.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from ai_reviewer.agent import MissingCredentialsError
from ai_reviewer.config import Settings
from ai_reviewer.runner import review_diff

from .scoring import load_cases, make_diff, score_case, summarize, write_checkout


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", action="append", help="run only these case ids")
    ap.add_argument("--model", help="override the model")
    ap.add_argument("--verbose", "-v", action="store_true")
    ap.add_argument("--json", type=Path, help="write per-case results here")
    args = ap.parse_args(argv)

    settings = Settings.from_env()
    if args.model:
        settings = Settings(**{**asdict(settings), "model": args.model})

    cases = load_cases()
    if args.case:
        cases = [c for c in cases if c["id"] in set(args.case)]
        if not cases:
            print("No matching cases.", file=sys.stderr)
            return 2

    scores, rows = [], []
    for case in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_checkout(case, root)
            try:
                outcome = review_diff(make_diff(case), settings, repo_root=root)
            except MissingCredentialsError:
                print("Set ANTHROPIC_API_KEY to run the live benchmark.", file=sys.stderr)
                return 2
        found = outcome.plan.kept
        score = score_case(case, found)
        scores.append(score)
        mark = "PASS" if score.passed else "FAIL"
        print(
            f"{mark}  {case['id']:<24} hits {score.hits}/{score.expected}"
            f"  false+ {len(score.false_positives)}"
            f"  tokens {outcome.run.input_tokens}/{outcome.run.output_tokens}"
        )
        if args.verbose or not score.passed:
            for fnd in found:
                print(f"      {fnd.severity:<8} {fnd.path}:{fnd.line} [{fnd.category}] {fnd.title}")
        rows.append(
            {
                "case": case["id"],
                "passed": score.passed,
                "hits": score.hits,
                "expected": score.expected,
                "findings": [fnd.model_dump() for fnd in found],
            }
        )

    s = summarize(cases, scores)
    print(
        f"\nrecall {s.recall:.0%} | clean diffs with no comments {s.clean_pass_rate:.0%}"
        f" | false positives {s.false_positives} | passed {s.passed}/{s.total}"
    )
    if args.json:
        args.json.write_text(json.dumps({"summary": asdict(s), "cases": rows}, indent=2))
    return 0 if s.passed == s.total else 1


if __name__ == "__main__":
    raise SystemExit(main())
