"""read_file — read a file's contents with optional line range."""

from __future__ import annotations

from pathlib import Path

from .base import ToolResult


class ReadFileTool:
    name = "read_file"
    description = (
        "Read the contents of a file. Returns the full file content with line numbers. "
        "Useful for inspecting source code, tests, configuration files, etc."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File path to read (relative to project root).",
            },
            "start_line": {
                "type": "integer",
                "description": "Optional start line number (1-indexed). Defaults to 1.",
                "default": 1,
            },
            "end_line": {
                "type": "integer",
                "description": "Optional end line number (1-indexed, inclusive). Defaults to end of file.",
            },
        },
        "required": ["path"],
    }

    def run(self, target_dir: str | Path, path: str, start_line: int = 1, end_line: int | None = None) -> ToolResult:
        file_path = Path(target_dir) / path
        if not file_path.exists():
            return ToolResult(content="", success=False, error=f"File not found: {path}")
        if not file_path.is_file():
            return ToolResult(content="", success=False, error=f"Not a file: {path}")

        lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        total = len(lines)
        start = max(1, start_line)
        end = min(total, end_line) if end_line is not None else total

        if start > total:
            return ToolResult(content="", success=False, error=f"Start line {start} exceeds file length ({total})")

        output_lines = []
        for i in range(start - 1, end):
            output_lines.append(f"{i + 1:4d}\t{lines[i]}")
        return ToolResult(content="\n".join(output_lines), success=True)
