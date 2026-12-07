# Roadmap

Ideas are welcome. Open an issue before large changes.

## Next

- [ ] Read `.ai-review.toml` from the base branch in the Action, so a PR can't
      change its own review settings.
- [ ] Publish live benchmark results per release, in `evals/results/`.
- [ ] Grow the benchmark to 50+ cases: concurrency, resource leaks, timezone
      bugs, TypeScript and Go.
- [ ] Prompt caching for the system prompt and tool definitions.

## Later

- [ ] Incremental review: on `synchronize`, review only commits since the last review.
- [ ] Reply handling: when a developer answers a comment ("this is intended"),
      learn it for the rest of the PR.
- [ ] Multi-line comments (`start_line` / `line`) for findings that span a block.
- [ ] GitLab merge request support.
- [ ] Publish to PyPI.

## Not planned

- Approving or blocking PRs. The reviewer is a second pair of eyes, not a gate.
- Style and formatting comments. Linters do that better and for free.
