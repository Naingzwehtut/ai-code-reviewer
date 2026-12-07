# Contributing

Thanks for helping make AI code review less noisy and more useful.

## Setup

```bash
git clone https://github.com/Naingzwehtut/ai-code-reviewer
cd ai-code-reviewer
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before you open a pull request

```bash
ruff format .
ruff check .
pytest
```

The unit tests never call the API; they use fake clients in `tests/fakes.py`.
If you change prompts, tools or policy, please also run the live benchmark
(it needs `ANTHROPIC_API_KEY` and costs a few cents):

```bash
python -m evals.run_evals
```

and paste the summary line into your PR description.

## Adding a benchmark case

The benchmark is the best place to contribute. A case is one JSON file in
`evals/cases/`:

```json
{
  "id": "short-kebab-id",
  "description": "What's wrong, in one line",
  "path": "app/file.py",
  "before": "...file contents before the change...",
  "after": "...file contents after the change...",
  "expect": [{"line": 3, "category": ["bug"]}]
}
```

- `expect` lists the bugs the reviewer should find, by line in the *after* file.
  That line must be an added line, since reviewers comment only on what a PR changes.
- Use `"expect": []` for a clean change where any comment is a false positive.
- `context` (optional) adds other files to the checkout the agent can read.

`pytest` checks every case is well formed.

## Design rules

These keep the project trustworthy; changes that break them need a good reason.

1. **The model suggests, code decides.** Anything posted to GitHub goes through
   `policy.py`. New filters belong there, not in the prompt.
2. **Read-only.** The agent's tools never write to the repository or GitHub.
   Only the runner posts, and only a `COMMENT` review: never approve or block.
3. **Diff and repository content is untrusted.** It may contain prompt injection.
4. **Quiet over clever.** A missed nit costs little; a wrong comment costs trust.

## Commit messages

Short, imperative, with a type prefix: `feat:`, `fix:`, `docs:`, `test:`,
`evals:`, `ci:`, `refactor:`.
