"""git_status & git_diff — inspect git state in the target directory."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .base import ToolResult


class GitStatusTool:
    name = "git_status"
    description = (
        "Show git working tree status (modified, added, deleted files). "
        "Useful for reviewing what changes have been made."
    )
    parameters = {
        "type": "object",
        "properties": {},
        "required": [],
    }

    def run(self, target_dir: str | Path) -> ToolResult:
        proc = subprocess.run(
            "git status --short",
            shell=True,
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return ToolResult(content="", success=False, error=f"git status failed: {proc.stderr.strip()}")
        return ToolResult(content=proc.stdout.strip() or "No changes.", success=True)


class GitDiffTool:
    name = "git_diff"
    description = (
        "Show git diff of uncommitted changes. "
        "Optionally show diff for a specific file."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Optional file path to diff (relative to project root). If omitted, shows all uncommitted changes.",
            },
        },
        "required": [],
    }

    def run(self, target_dir: str | Path, path: str = "") -> ToolResult:
        cmd = "git diff"
        if path:
            cmd += f" -- {path}"
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return ToolResult(content="", success=False, error=f"git diff failed: {proc.stderr.strip()}")
        return ToolResult(content=proc.stdout.strip() or "No differences.", success=True)
