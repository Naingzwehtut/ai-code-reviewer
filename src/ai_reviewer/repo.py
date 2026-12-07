"""Read-only, sandboxed access to the repository checkout.

The reviewer reads surrounding code to understand a change (callers, types,
config). Paths must stay inside the repository root and secret-looking files are
never readable, so code or comments in a pull request can't steer the agent into
leaking credentials.
"""

from __future__ import annotations

import re
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next"}
TEXT_SUFFIXES = {
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".kt",
    ".go",
    ".rb",
    ".rs",
    ".cs",
    ".php",
    ".swift",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".sql",
    ".sh",
    ".md",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".html",
    ".css",
    ".scss",
    ".vue",
    ".svelte",
    ".txt",
}
SECRET_NAMES = re.compile(
    r"(^\.env|secret|credential|\.pem$|\.key$|\.p12$|id_rsa|id_ed25519)", re.I
)


class RepoAccessError(ValueError):
    pass


class RepoBrowser:
    def __init__(self, root: Path, max_file_bytes: int = 300_000):
        self.root = root.resolve()
        self.max_file_bytes = max_file_bytes

    def _resolve(self, rel: str) -> Path:
        path = (self.root / rel).resolve()
        if path != self.root and self.root not in path.parents:
            raise RepoAccessError(f"Path {rel!r} is outside the repository.")
        if SECRET_NAMES.search(path.name):
            raise RepoAccessError(f"Refusing to read {rel!r}: it may contain secrets.")
        return path

    def _files(self) -> list[Path]:
        out = []
        for p in self.root.rglob("*"):
            rel_parts = p.relative_to(self.root).parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            if p.is_file() and p.suffix in TEXT_SUFFIXES and not SECRET_NAMES.search(p.name):
                out.append(p)
        return sorted(out)

    def search(self, pattern: str, limit: int = 40) -> list[dict]:
        """Case-insensitive literal search, for finding callers and definitions."""
        if len(pattern) < 3:
            raise RepoAccessError("Search pattern must be at least 3 characters.")
        needle = pattern.lower()
        hits: list[dict] = []
        for p in self._files():
            try:
                lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for n, line in enumerate(lines, 1):
                if needle in line.lower():
                    rel = p.relative_to(self.root).as_posix()
                    hits.append({"path": rel, "line": n, "text": line.strip()[:200]})
                    if len(hits) >= limit:
                        return hits
        return hits

    def read_file(self, rel: str, start: int = 1, end: int | None = None) -> dict:
        path = self._resolve(rel)
        if not path.is_file():
            raise RepoAccessError(f"No such file {rel!r}.")
        if path.stat().st_size > self.max_file_bytes:
            raise RepoAccessError(f"{rel!r} is too large to read.")
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        start = max(1, start)
        end = min(len(lines), end or start + 249)
        numbered = "\n".join(f"{n:>5}  {lines[n - 1]}" for n in range(start, end + 1))
        return {
            "path": rel,
            "start": start,
            "end": end,
            "total_lines": len(lines),
            "content": numbered,
        }
