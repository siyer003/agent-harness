"""edit_file — find-and-replace edits within a file."""

from __future__ import annotations

from pathlib import Path

from .base import ToolResult


class EditFileTool:
    name = "edit_file"
    description = (
        "Edit a file by replacing an old string with a new string. "
        "The old_string must appear exactly once in the file. "
        "This is the primary tool for modifying source code."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File path to edit (relative to project root).",
            },
            "old_string": {
                "type": "string",
                "description": "The exact string to find and replace.",
            },
            "new_string": {
                "type": "string",
                "description": "The replacement string.",
            },
            "start_line": {
                "type": "integer",
                "description": (
                    "Optional 1-based first line of the region to edit. "
                    "Use this when old_string occurs multiple times."
                ),
            },
            "end_line": {
                "type": "integer",
                "description": (
                    "Optional 1-based last line of the region to edit, inclusive."
                ),
            },
        },
        "required": ["path", "old_string", "new_string"],
    }

    def run(
    self,
    target_dir: str | Path,
    path: str,
    old_string: str,
    new_string: str,
    start_line: int | None = None,
    end_line: int | None = None,
    ) -> ToolResult:
        file_path = Path(target_dir) / path

        if not file_path.exists():
            return ToolResult(
                content="",
                success=False,
                error=f"File not found: {path}",
            )

        if not file_path.is_file():
            return ToolResult(
                content="",
                success=False,
                error=f"Not a file: {path}",
            )

        content = file_path.read_text(encoding="utf-8")
        lines = content.splitlines(keepends=True)

        total_lines = len(lines)

        # If no line range is provided, search the entire file.
        start = start_line if start_line is not None else 1
        end = end_line if end_line is not None else total_lines

        if start < 1 or end < 1:
            return ToolResult(
                content="",
                success=False,
                error="Line numbers must be >= 1",
            )

        if start > total_lines:
            return ToolResult(
                content="",
                success=False,
                error=f"start_line {start} exceeds file length ({total_lines})",
            )

        if end > total_lines:
            end = total_lines

        if start > end:
            return ToolResult(
                content="",
                success=False,
                error="start_line must be <= end_line",
            )

        # Extract only the requested region.
        selected_content = "".join(lines[start - 1:end])

        count = selected_content.count(old_string)

        if count == 0:
            return ToolResult(
                content="",
                success=False,
                error=(
                    f"String not found in {path}"
                    f" within lines {start}-{end}"
                ),
            )

        if count > 1:
            return ToolResult(
                content="",
                success=False,
                error=(
                    f"String found {count} times in {path}"
                    f" within lines {start}-{end} — must be unique. "
                    f"Consider more context or narrow the line range."
                ),
            )

        # Replace inside the selected region.
        updated_selected_content = selected_content.replace(
            old_string,
            new_string,
            1,
        )

        # Put the modified region back into the file.
        lines[start - 1:end] = [updated_selected_content]

        new_content = "".join(lines)

        file_path.write_text(new_content, encoding="utf-8")

        return ToolResult(
            content=f"✅ Edited {path} (1 replacement, lines {start}-{end})",
            success=True,
        )