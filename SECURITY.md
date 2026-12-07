# Security policy

## Reporting a vulnerability

Please **do not** open a public issue. Use GitHub's
[private vulnerability reporting](https://github.com/Naingzwehtut/ai-code-reviewer/security/advisories/new).
You should get a response within a week.

## What counts

This tool reads untrusted code from pull requests and passes it to a language
model, so the interesting bugs are:

- **Prompt injection that changes what gets posted**: e.g. a diff that makes the
  reviewer comment outside the changed lines, post many comments, or leak content.
- **Sandbox escapes in the repository browser** (`repo.py`): reading files outside
  the checkout, or reading files that look like secrets (`.env`, keys, credentials).
- **Token exposure**: anything that could print or post `ANTHROPIC_API_KEY` or
  `GITHUB_TOKEN`.
- **Workflow risks** in `action.yml` or the example workflows.

## Safe usage

- Use the `pull_request` trigger, not `pull_request_target`. With `pull_request`,
  fork PRs get no secrets, and the action skips them with a warning.
- Give the workflow only `contents: read` and `pull-requests: write`.
- The reviewer never approves or requests changes. Treat its comments as hints,
  not as a security gate.
