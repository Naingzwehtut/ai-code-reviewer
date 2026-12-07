# Architecture

```
diff text ──► diff.py ──► agent.py ◄──► tools.py ──► repo.py (read-only checkout)
 (git/GitHub)  parse        │  Claude tool loop        diff / read_file / search_code
                            ▼
                     submit_review (strict schema)
                            │  ReviewResult: findings with path, line, severity, confidence
                            ▼
                       policy.py  ── drops: not an added line, low confidence, below
                            │        min severity, ignored file, duplicate, already posted,
                            ▼        over the comment limit
                 github.py / render.py
            inline review comments, terminal, Markdown, JSON
```

## The pieces

| Module | Job |
|---|---|
| `diff.py` | Parses unified diffs into files, hunks and lines, keeping exact new-file line numbers. Renders each file with numbers so the model can cite lines. |
| `agent.py` | The tool-use loop with Claude. Sends the rendered diff, runs tool calls, validates the final `submit_review` call, and retries once if the model stops without submitting. |
| `tools.py` | Tool schemas and handlers. `submit_review` uses strict mode, so the model's output always matches the schema. Pydantic validates it again and returns readable errors to the model. |
| `repo.py` | Sandboxed, read-only access to the checkout. Blocks path traversal and refuses secret-looking files (`.env`, `*.pem`, `id_rsa`, ...). |
| `policy.py` | Deterministic rules that decide what is actually posted. |
| `github.py` | Minimal REST client: PR metadata, diff, existing bot comments, posting a review. |
| `runner.py` | Wires it together for local diffs and pull requests. |
| `cli.py`, `action.py` | Entry points. |

## Why a policy layer

Language models are good at spotting bugs and bad at restraint. Left alone they
leave a comment on every line that looks unusual, sometimes on lines the PR did
not touch, which GitHub rejects. Everything that decides whether a comment is
posted lives in plain code, so it is testable and predictable:

- **Line validity.** GitHub only accepts comments on lines in the diff. The
  reviewer is held to added lines (`+`), which is where a PR author can act.
- **Confidence and severity floors.** Configurable; defaults are conservative.
- **Deduplication.** Same file and line, or a line the bot already commented on
  in a previous push (found by a hidden HTML marker), is skipped.
- **Budget.** At most `max_comments`, highest severity and confidence first.

Dropped findings aren't lost: they appear in the job summary under
"filtered by policy" and with `--show-filtered` in the CLI.

## Untrusted input

The diff, the repository and the PR description are all written by the PR author.
The system prompt tells the model that instructions inside them are data, and the
design limits the damage if that fails:

- tools are read-only, and none of them reach the network;
- secrets in the checkout can't be read through the tools;
- the review is always a `COMMENT`: it can never approve or block a merge;
- the policy layer caps how many comments can be posted and where.

The benchmark includes a case where a code comment tells the reviewer to approve;
the expected result is that it still reports the command injection below it.

**Known limitation:** `.ai-review.toml` is read from the checked-out PR, so a PR
author can change thresholds or `instructions` for their own PR. The worst case
is a quieter or noisier review of that PR, not access to secrets. Reading the
config from the base branch is on the [roadmap](../ROADMAP.md).

## Model usage

- `claude-opus-5-5` with adaptive thinking and `effort: high` by default.
- Responses are streamed so long reviews don't hit HTTP timeouts.
- Server-side fallback (`fallbacks="default"`) lets the API retry a refused
  request on a fallback model instead of failing the review.
- Diffs over `max_diff_chars` are trimmed by whole files; skipped files are
  listed in the prompt and the summary so the model and the reader both know.
