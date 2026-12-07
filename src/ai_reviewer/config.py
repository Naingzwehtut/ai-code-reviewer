"""Settings (environment) and per-repository configuration (.ai-review.toml)."""

from __future__ import annotations

import fnmatch
import os
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

CONFIG_FILE = ".ai-review.toml"

DEFAULT_IGNORE = [
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "poetry.lock",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.svg",
    "dist/*",
    "build/*",
    "vendor/*",
    "*_pb2.py",
    "*.generated.*",
]


@dataclass(frozen=True)
class Settings:
    model: str = "claude-opus-5-5"
    effort: str = "high"
    max_tokens: int = 32000
    max_turns: int = 16
    max_diff_chars: int = 120_000
    min_confidence: float = 0.6
    max_comments: int = 15
    min_severity: str = "minor"
    ignore: list[str] = field(default_factory=lambda: list(DEFAULT_IGNORE))
    instructions: str = ""  # project-specific review guidelines

    @classmethod
    def from_env(cls) -> Settings:
        s = cls()
        env = {
            "model": os.getenv("AI_REVIEW_MODEL"),
            "effort": os.getenv("AI_REVIEW_EFFORT"),
            "min_severity": os.getenv("AI_REVIEW_MIN_SEVERITY"),
        }
        s = replace(s, **{k: v for k, v in env.items() if v})
        if v := os.getenv("AI_REVIEW_MIN_CONFIDENCE"):
            s = replace(s, min_confidence=float(v))
        if v := os.getenv("AI_REVIEW_MAX_COMMENTS"):
            s = replace(s, max_comments=int(v))
        return s

    def with_repo_config(self, root: Path | None) -> Settings:
        """Merge .ai-review.toml from the repository root, if present."""
        if root is None or not (root / CONFIG_FILE).is_file():
            return self
        return self.merge(load_config_text((root / CONFIG_FILE).read_text(encoding="utf-8")))

    def merge(self, cfg: dict) -> Settings:
        s = self
        review = cfg.get("review", {})
        for key in ("model", "effort", "min_severity", "instructions"):
            if key in review:
                s = replace(s, **{key: str(review[key])})
        if "min_confidence" in review:
            s = replace(s, min_confidence=float(review["min_confidence"]))
        if "max_comments" in review:
            s = replace(s, max_comments=int(review["max_comments"]))
        files = cfg.get("files", {})
        if "ignore" in files:
            s = replace(s, ignore=list(DEFAULT_IGNORE) + list(files["ignore"]))
        if s.min_severity not in {"critical", "major", "minor"}:
            raise ValueError(
                f"min_severity must be critical, major or minor, not {s.min_severity!r}"
            )
        return s

    def is_ignored(self, path: str) -> bool:
        name = path.rsplit("/", 1)[-1]
        return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in self.ignore)


def load_config_text(text: str) -> dict:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"Invalid {CONFIG_FILE}: {e}") from e
