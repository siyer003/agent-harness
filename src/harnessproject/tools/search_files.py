"""search_files — search for a pattern within files using ripgrep-style grep."""

from __future__ import annotations

import re
from pathlib import Path

from .base import ToolResult


class SearchFilesTool:
    name = "search_files"
    description = (
        "Search for a regex pattern in files. Returns matching file paths with line numbers and snippets."
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "Regex pattern to search for (case-insensitive).",
            },
            "path": {
                "type": "string",
                "description": "Directory to search in (relative to project root). Defaults to '.'.",
                "default": ".",
            },
            "glob": {
                "type": "string",
                "description": "Optional file glob to filter (e.g. '*.py').",
            },
        },
        "required": ["pattern"],
    }

    def run(self, target_dir: str | Path, pattern: str, path: str = ".", glob: str = "") -> ToolResult:
        search_dir = Path(target_dir) / path
        if not search_dir.exists():
            return ToolResult(content="", success=False, error=f"Path not found: {path}")

        try:
            regex = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
        except re.error as e:
            return ToolResult(content="", success=False, error=f"Invalid regex: {e}")

        results: list[str] = []
        glob_pattern = glob or "*"

        for file_path in sorted(search_dir.rglob(glob_pattern)):
            if not file_path.is_file():
                continue
            if file_path.suffix in (".pyc", ".pyo", ".so", ".dylib"):
                continue
            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            for i, line in enumerate(content.splitlines(), 1):
                if regex.search(line):
                    rel = file_path.relative_to(Path(target_dir))
                    results.append(f"{rel}:{i}: {line.strip()}")

        if not results:
            return ToolResult(content="No matches found.", success=True)

        return ToolResult(content="\n".join(results[:100]), success=True)
