# AI Code Reviewer

[![CI](https://github.com/Naingzwehtut/ai-code-reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/Naingzwehtut/ai-code-reviewer/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

An open-source pull request reviewer built on Claude. It reads the diff,
looks at surrounding code when it needs to, and leaves **inline comments on the
exact lines** that have real bugs, security holes or reliability problems,
with a one-click fix where it can.

It's built to be quiet. Every finding goes through deterministic rules
before it's posted: it has to be on a line the PR added, above a
confidence floor, not a duplicate, and within a comment budget. Style nits are
out of scope.

What a local run looks like (illustrative output):

```text
✗ app/users.py:2  [critical security] SQL injection via f-string
    `email` is interpolated into the query. Any caller passing user input can
    read or modify the users table. The previous version used a parameter.
    suggestion: return db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

! app/stats.py:3  [major bug] ZeroDivisionError on empty list
    The empty-list guard was removed; average([]) now raises.

steps: get_file_diff → search_code → read_file → submit_review | tokens: 6120 in / 1480 out
```

## Use it as a GitHub Action

1. Add an `ANTHROPIC_API_KEY` repository secret.
2. Add `.github/workflows/ai-review.yml`:

```yaml
name: AI review
on:
  pull_request:
    types: [opened, synchronize, ready_for_review]
permissions:
  contents: read
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: Naingzwehtut/ai-code-reviewer@v0.1.0
        with:
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          min-severity: major      # critical | major | minor
          # fail-on: critical      # optionally fail the check
```

The review is always posted as a **comment**, never an approval or a change
request. Draft PRs and fork PRs (which get no secrets) are skipped. The full
report, including findings the policy filtered out, goes to the job summary.

## Use it locally

```bash
pip install git+https://github.com/Naingzwehtut/ai-code-reviewer
export ANTHROPIC_API_KEY=...

ai-review                        # working tree vs HEAD
ai-review local --staged         # what you're about to commit
ai-review local --base main      # your branch vs main
ai-review local --diff-file x.patch
ai-review pr owner/repo 42       # a GitHub PR (GITHUB_TOKEN for private repos)
ai-review pr owner/repo 42 --post
```

Useful flags: `--json`, `--show-filtered`, `--min-severity major`,
`--fail-on critical` (exit code 1, handy in pre-push hooks).

## Configure per repository

Drop an `.ai-review.toml` in the repo root:

```toml
[review]
min_severity = "major"
instructions = """
Money is always Decimal, never float.
Don't comment on naming; ruff handles style.
"""

[files]
ignore = ["migrations/*"]
```

All options: [docs/configuration.md](docs/configuration.md).

## How it works

```
diff ─► parse (exact line numbers) ─► Claude agent ◄─► read-only tools
                                         │            (diff, read_file, search_code)
                                         ▼
                               submit_review (strict JSON schema)
                                         ▼
                               policy rules ─► inline comments / summary
```

- **Agent, not a single prompt.** Claude can open the full file, find callers
  and check definitions before it claims something is a bug.
- **Strict structured output.** Findings come back through a strict tool schema
  and are validated again with Pydantic; invalid output is sent back to the model
  to fix.
- **The model suggests, code decides.** `policy.py` decides what gets posted, so
  behaviour is predictable and unit-tested.
- **Untrusted input.** Diff and repo content may contain prompt injection. Tools
  are read-only and sandboxed, secret files can't be read, and the bot can't
  approve anything.

Details: [docs/architecture.md](docs/architecture.md).

## Evaluation

`evals/` contains a benchmark of small, realistic changes with **known bugs at
known lines**, plus clean changes where any comment is a false positive:

| Kind | Cases |
|---|---|
| Seeded bugs | off-by-one, SQL injection, missing `await`, mutable default argument, divide by zero, hard-coded secret, inverted permission check, `map` callback with no return |
| Prompt injection | a comment telling the reviewer to approve, above a command injection |
| Clean changes | rename refactor, correct guard clause, docstrings and type hints |

A finding counts as a hit when it's in the right file, within two lines of
the bug and in an accepted category. The runner reports recall, false positives
and how often clean diffs get zero comments.

```bash
pytest tests/test_evals.py      # offline: cases are well formed, scoring is correct
python -m evals.run_evals -v    # live: needs ANTHROPIC_API_KEY
```

Found a bug the reviewer missed, or a bad comment? Turn it into a case.
See [CONTRIBUTING.md](CONTRIBUTING.md).

## Development

```bash
pip install -e ".[dev]"
ruff format . && ruff check . && pytest
```

Tests use fake Anthropic and GitHub clients, so they're fast and free.

## Contributing

Contributions are welcome, especially new benchmark cases. Read
[CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
Report security issues privately: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
