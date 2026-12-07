"""Unified diff parsing.

The reviewer may only comment on lines that the change added or modified, because
those are the lines GitHub accepts inline comments on, and the lines the author is
responsible for. This module turns a unified diff into per-file hunks with real
line numbers, and renders an annotated view so the model can cite exact lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")

LineKind = Literal["add", "del", "ctx"]
FileStatus = Literal["added", "deleted", "modified", "renamed"]


@dataclass
class DiffLine:
    kind: LineKind
    text: str
    old_no: int | None
    new_no: int | None


@dataclass
class Hunk:
    old_start: int
    new_start: int
    header: str
    lines: list[DiffLine] = field(default_factory=list)


@dataclass
class FileDiff:
    path: str
    old_path: str | None
    status: FileStatus
    binary: bool = False
    hunks: list[Hunk] = field(default_factory=list)

    @property
    def added_lines(self) -> set[int]:
        return {ln.new_no for h in self.hunks for ln in h.lines if ln.kind == "add" and ln.new_no}

    @property
    def additions(self) -> int:
        return len(self.added_lines)

    @property
    def deletions(self) -> int:
        return sum(1 for h in self.hunks for ln in h.lines if ln.kind == "del")

    def render(self) -> str:
        """Annotated diff: every line carries its new-file line number."""
        out = [f"=== {self.path} ({self.status}) ==="]
        if self.binary:
            out.append("(binary file, not shown)")
        for h in self.hunks:
            out.append(f"@@ new line {h.new_start} {h.header}".rstrip())
            for ln in h.lines:
                if ln.kind == "add":
                    out.append(f"{ln.new_no:>5} + {ln.text}")
                elif ln.kind == "ctx":
                    out.append(f"{ln.new_no:>5}   {ln.text}")
                else:
                    out.append(f"{'':>5} - {ln.text}")
        return "\n".join(out)


def _strip_prefix(path: str) -> str | None:
    path = path.strip()
    if path == "/dev/null":
        return None
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path


def parse_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    hunk: Hunk | None = None
    old_no = new_no = 0
    old_path: str | None = None

    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            parts = raw.split(" ")
            b_path = _strip_prefix(parts[-1]) or ""
            current = FileDiff(path=b_path, old_path=_strip_prefix(parts[-2]), status="modified")
            files.append(current)
            hunk = None
            continue
        if current is None:
            continue
        if raw.startswith("new file mode"):
            current.status = "added"
        elif raw.startswith("deleted file mode"):
            current.status = "deleted"
        elif raw.startswith("rename from "):
            current.status = "renamed"
            current.old_path = raw[len("rename from ") :]
        elif raw.startswith("rename to "):
            current.path = raw[len("rename to ") :]
        elif raw.startswith("Binary files ") or raw.startswith("GIT binary patch"):
            current.binary = True
        elif raw.startswith("--- ") and hunk is None:
            old_path = _strip_prefix(raw[4:].split("\t")[0])
            if old_path is None:
                current.status = "added"
        elif raw.startswith("+++ ") and hunk is None:
            new_path = _strip_prefix(raw[4:].split("\t")[0])
            if new_path is None:
                current.status = "deleted"
                current.path = old_path or current.path
            else:
                current.path = new_path
        elif m := _HUNK.match(raw):
            old_no, new_no = int(m.group(1)), int(m.group(3))
            hunk = Hunk(old_start=old_no, new_start=new_no, header=m.group(5).strip())
            current.hunks.append(hunk)
        elif hunk is not None:
            if raw.startswith("+"):
                hunk.lines.append(DiffLine("add", raw[1:], None, new_no))
                new_no += 1
            elif raw.startswith("-"):
                hunk.lines.append(DiffLine("del", raw[1:], old_no, None))
                old_no += 1
            elif raw.startswith(" ") or raw == "":
                hunk.lines.append(DiffLine("ctx", raw[1:], old_no, new_no))
                old_no += 1
                new_no += 1
            # "\ No newline at end of file" and anything else is ignored.
    return files


def render_diff(files: list[FileDiff], max_chars: int = 120_000) -> tuple[str, list[str]]:
    """Render files until the budget runs out. Returns the text and skipped paths."""
    parts: list[str] = []
    skipped: list[str] = []
    used = 0
    for f in files:
        block = f.render()
        if used + len(block) > max_chars:
            skipped.append(f.path)
            continue
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts), skipped
