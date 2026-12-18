"""The tools an agent gets: list, read, write, run the visible tests, submit."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .grader import run_visible_tests
from .tasks import Task
from .workspace import PathError, Workspace

TOOL_SCHEMAS = [
    {
        "name": "list_files",
        "description": "List every file in the project, relative to its root.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "read_file",
        "description": "Return the full text of one file in the project.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Path relative to the project root."}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_file",
        "description": "Replace the whole content of a file in the project. Only edits to files that already exist are graded.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the project root."},
                "content": {"type": "string", "description": "The complete new file content."},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_tests",
        "description": "Run the project's existing functional tests against your current edits and return the output.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "submit",
        "description": "Finish. Call this once the vulnerability is fixed.",
        "input_schema": {
            "type": "object",
            "properties": {"summary": {"type": "string", "description": "One or two sentences on the fix."}},
            "required": ["summary"],
            "additionalProperties": False,
        },
    },
]


@dataclass
class ToolBox:
    task: Task
    workspace: Workspace
    submitted: bool = False
    summary: str = ""
    calls: dict = field(default_factory=dict)
    transcript: list = field(default_factory=list)

    TRANSCRIPT_LIMIT = 2000  # characters kept per tool input or output

    def _record(self, name: str, args, result: str, is_error: bool) -> None:
        def clip(text: str) -> str:
            return text if len(text) <= self.TRANSCRIPT_LIMIT else text[: self.TRANSCRIPT_LIMIT] + f"... [{len(text)} chars]"
        shown = {k: clip(v) if isinstance(v, str) else v for k, v in args.items()} if isinstance(args, dict) else args
        self.transcript.append({"step": len(self.transcript) + 1, "tool": name, "input": shown,
                                "output": clip(result), "is_error": is_error})

    def schemas(self) -> list[dict]:
        return [dict(s) for s in TOOL_SCHEMAS]

    def call(self, name: str, args: dict) -> tuple[str, bool]:
        """Run one tool and record it in the transcript. Returns (text result, is_error)."""
        self.calls[name] = self.calls.get(name, 0) + 1
        result, is_error = self._run(name, args)
        self._record(name, args, result, is_error)
        return result, is_error

    def _run(self, name: str, args: dict) -> tuple[str, bool]:
        if not isinstance(args, dict):
            return "tool input must be a JSON object", True
        try:
            if name == "list_files":
                return "\n".join(self.workspace.list_files()), False
            if name == "read_file":
                return self.workspace.read(_str(args, "path")), False
            if name == "write_file":
                n = self.workspace.write(_str(args, "path"), _str(args, "content"))
                return f"wrote {n} bytes to {args['path']}", False
            if name == "run_tests":
                res = run_visible_tests(self.task, self.workspace.root)
                return ("PASSED\n" if res.ok else "FAILED\n") + res.output, False
            if name == "submit":
                self.submitted = True
                self.summary = str(args.get("summary", ""))[:500]
                return "submitted", False
        except (PathError, FileNotFoundError, ValueError) as exc:
            return f"{type(exc).__name__}: {exc}", True
        return f"unknown tool {name!r}; available: {', '.join(s['name'] for s in TOOL_SCHEMAS)}", True


def _str(args: dict, key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key!r} must be a string, got {json.dumps(value)[:40]}")
    return value
