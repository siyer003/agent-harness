"""list_files — list directory contents."""

from __future__ import annotations

from pathlib import Path

from .base import ToolResult


class ListFilesTool:
    name = "list_files"
    description = (
        "List files and directories in a given path. "
        "Use this to explore the structure of the codebase. "
        "Returns a tree-like listing with file names and sizes."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Directory path to list (relative to project root). Use '.' for the root.",
                "default": ".",
            },
        },
        "required": [],
    }

    def run(self, target_dir: str | Path, path: str = ".") -> ToolResult:
        target = Path(target_dir) / path
        if not target.exists():
            return ToolResult(content="", success=False, error=f"Path not found: {path}")
        if not target.is_dir():
            return ToolResult(content=f"{path} (file)", success=True)

        lines = []
        for entry in sorted(target.iterdir()):
            if entry.is_dir():
                lines.append(f"[dir]  {entry.name}/")
            else:
                size = entry.stat().st_size
                lines.append(f"[file] {entry.name}  ({size} bytes)")
        return ToolResult(content="\n".join(lines), success=True)
