"""Tools for the review agent: read-only context plus one strict submit tool."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from .diff import FileDiff
from .models import ReviewResult
from .repo import RepoAccessError, RepoBrowser


class FileDiffInput(BaseModel):
    path: str


class ReadFileInput(BaseModel):
    path: str
    start: int = Field(default=1, ge=1)
    end: int | None = None


class SearchCodeInput(BaseModel):
    pattern: str = Field(min_length=3)


def _schema(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema.pop("title", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    return schema


SUBMIT_REVIEW_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "findings"],
    "properties": {
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "path",
                    "line",
                    "severity",
                    "category",
                    "title",
                    "explanation",
                    "suggestion",
                    "confidence",
                ],
                "properties": {
                    "path": {"type": "string"},
                    "line": {"type": "integer"},
                    "severity": {"type": "string", "enum": ["critical", "major", "minor"]},
                    "category": {
                        "type": "string",
                        "enum": [
                            "bug",
                            "security",
                            "performance",
                            "reliability",
                            "maintainability",
                        ],
                    },
                    "title": {"type": "string"},
                    "explanation": {"type": "string"},
                    "suggestion": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "confidence": {"type": "number"},
                },
            },
        },
    },
}


def tool_definitions(has_repo: bool) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "name": "get_file_diff",
            "description": (
                "Show the annotated diff for one changed file. Added lines are marked '+' "
                "and carry their line number in the new file; cite those numbers."
            ),
            "input_schema": _schema(FileDiffInput),
        },
    ]
    if has_repo:
        tools += [
            {
                "name": "read_file",
                "description": (
                    "Read a file from the repository at the new version, with line numbers "
                    "(up to 250 lines per call). Use it to see code around a change."
                ),
                "input_schema": _schema(ReadFileInput),
            },
            {
                "name": "search_code",
                "description": (
                    "Case-insensitive literal search across the repository, e.g. to find "
                    "callers of a changed function or where a value is defined."
                ),
                "input_schema": _schema(SearchCodeInput),
            },
        ]
    tools.append(
        {
            "name": "submit_review",
            "description": (
                "Submit the review exactly once when you are done. Each finding must point "
                "to an added ('+') line in the diff. An empty findings list is a valid "
                "review. suggestion is replacement code for that single line, or null."
            ),
            "strict": True,
            "input_schema": SUBMIT_REVIEW_SCHEMA,
        }
    )
    return tools


@dataclass
class ToolOutcome:
    name: str
    input: dict[str, Any]
    output: Any
    is_error: bool = False

    def as_content(self) -> str:
        return json.dumps(self.output, ensure_ascii=False, default=str)


class ToolBox:
    def __init__(self, files: list[FileDiff], repo: RepoBrowser | None):
        self.files = {f.path: f for f in files}
        self.repo = repo

    def run(self, name: str, raw: dict[str, Any]) -> ToolOutcome:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return ToolOutcome(name, raw, {"error": f"Unknown tool {name!r}"}, True)
        try:
            return ToolOutcome(name, raw, handler(raw))
        except ValidationError as e:
            details = [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
            return ToolOutcome(name, raw, {"error": "Invalid input", "details": details}, True)
        except (RepoAccessError, LookupError) as e:
            return ToolOutcome(name, raw, {"error": str(e)}, True)

    def _tool_get_file_diff(self, raw: dict[str, Any]) -> dict[str, Any]:
        args = FileDiffInput.model_validate(raw)
        f = self.files.get(args.path)
        if f is None:
            raise LookupError(f"{args.path!r} is not part of this change.")
        return {"diff": f.render()}

    def _tool_read_file(self, raw: dict[str, Any]) -> dict[str, Any]:
        if self.repo is None:
            raise LookupError("No repository checkout is available.")
        args = ReadFileInput.model_validate(raw)
        return self.repo.read_file(args.path, args.start, args.end)

    def _tool_search_code(self, raw: dict[str, Any]) -> dict[str, Any]:
        if self.repo is None:
            raise LookupError("No repository checkout is available.")
        args = SearchCodeInput.model_validate(raw)
        return {"matches": self.repo.search(args.pattern)}

    def _tool_submit_review(self, raw: dict[str, Any]) -> dict[str, Any]:
        ReviewResult.model_validate(raw)
        return {"status": "received"}
