"""run_command — execute a shell command in the target directory."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .base import ToolResult


class RunCommandTool:
    name = "run_command"
    description = (
        "Execute a shell command from the repository root (target directory). "
        "The command's working directory is ALWAYS the target directory, "
        "not the directory containing an individual source file. "
        "Use repository-relative paths for commands. "
        "Do not invent directories or file paths; inspect the repository "
        "with list_files/search_files when the path is unknown. "
        "Returns stdout, stderr, and exit code."
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "Shell command to execute from the repository root. "
                                "Use paths relative to the repository root. "
                                "Do not prepend the source file's directory unless it is actually part "
                                "of the repository path.",
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout in seconds. Defaults to 60.",
                "default": 60,
            },
        },
        "required": ["command"],
    }

    def run(self, target_dir: str | Path, command: str, timeout: int = 60) -> ToolResult:
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(target_dir),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(
                content="",
                success=False,
                error=f"Command timed out after {timeout}s: {command}",
            )
        except Exception as e:
            return ToolResult(content="", success=False, error=f"Failed to execute: {e}")

        stdout = proc.stdout
        stderr = proc.stderr
        exit_code = proc.returncode

        parts = []
        if stdout:
            parts.append(stdout.strip())
        if stderr:
            parts.append(f"STDERR:\n{stderr.strip()}")
        parts.append(f"EXIT_CODE: {exit_code}")

        content = "\n".join(parts)
        success = exit_code == 0
        return ToolResult(content=content, success=success, error=None if success else stderr[:500])
