# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [0.1.0] - 2026-12-07

### Added
- Review agent built on Claude with read-only tools (`get_file_diff`,
  `read_file`, `search_code`) and a strict `submit_review` schema.
- Policy layer that drops findings not on added lines, below the confidence or
  severity thresholds, duplicated, already posted, or over the comment limit.
- Unified diff parser that keeps exact new-file line numbers.
- GitHub client that posts inline review comments with one-click suggestions.
- `ai-review` CLI for local diffs, staged changes, diff files and pull requests.
- Composite GitHub Action with configurable thresholds and `fail-on`.
- `.ai-review.toml` per-repository configuration.
- Bug benchmark: 12 cases covering seeded bugs, clean changes and a
  prompt-injection attempt, with offline checks and a live runner.
