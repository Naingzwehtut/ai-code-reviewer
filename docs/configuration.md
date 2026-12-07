# Configuration

Settings come from three places, applied in this order (later wins):

1. Built-in defaults.
2. Environment variables, which the GitHub Action sets from its inputs.
3. `.ai-review.toml` at the repository root, if present.

## Reference

| Setting | Env var / Action input | `.ai-review.toml` | Default |
|---|---|---|---|
| Model | `AI_REVIEW_MODEL` / `model` | `review.model` | `claude-opus-5-5` |
| Effort | `AI_REVIEW_EFFORT` | `review.effort` | `high` |
| Lowest severity to post | `AI_REVIEW_MIN_SEVERITY` / `min-severity` | `review.min_severity` | `minor` |
| Confidence floor | `AI_REVIEW_MIN_CONFIDENCE` / `min-confidence` | `review.min_confidence` | `0.6` |
| Max inline comments | `AI_REVIEW_MAX_COMMENTS` / `max-comments` | `review.max_comments` | `15` |
| Project guidelines | - | `review.instructions` | empty |
| Extra ignored paths | - | `files.ignore` | lockfiles, minified and generated files, `dist/`, `build/`, `vendor/` |

Action-only inputs:

| Input | Meaning | Default |
|---|---|---|
| `anthropic-api-key` | Required. Store it as a repository secret. | - |
| `github-token` | Token used to read the PR and post the review. | `${{ github.token }}` |
| `fail-on` | Fail the job if a posted finding is at this severity or worse. | empty (never fail) |
| `post-review` | `false` writes only the job summary. | `true` |
| `review-drafts` | Also review draft PRs. | `false` |

Severities, most to least serious: `critical`, `major`, `minor`.

## `.ai-review.toml`

See [`examples/.ai-review.toml`](../examples/.ai-review.toml). `instructions` is
the most useful setting: tell the reviewer what your team cares about and what
it should leave alone.

```toml
[review]
min_severity = "major"
instructions = """
Money is always Decimal, never float.
Don't comment on naming or formatting; ruff handles that.
"""

[files]
ignore = ["migrations/*", "*.snap"]
```

`files.ignore` adds to the defaults; it doesn't replace them. Patterns are
matched with `fnmatch` against both the full path and the file name.

## Cost control

Each review is one agent run. Cost scales with diff size and how much
surrounding code the model chooses to read. To keep it down:

- ignore generated files and fixtures with `files.ignore`;
- review only on `opened` and `ready_for_review` instead of every push;
- leave `review-drafts` off;
- for large monorepos, lower `AI_REVIEW_EFFORT` to `medium`.
