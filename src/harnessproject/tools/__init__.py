"""Built-in tools for the harness."""

from .base import Tool, ToolRegistry, ToolResult
from .list_files import ListFilesTool
from .search_files import SearchFilesTool
from .read_file import ReadFileTool
from .edit_file import EditFileTool
from .run_command import RunCommandTool
from .git_tools import GitStatusTool, GitDiffTool


def build_default_registry() -> ToolRegistry:
    """Create a registry with all built-in tools."""
    registry = ToolRegistry()
    registry.register(ListFilesTool())
    registry.register(SearchFilesTool())
    registry.register(ReadFileTool())
    registry.register(EditFileTool())
    registry.register(RunCommandTool())
    registry.register(GitStatusTool())
    registry.register(GitDiffTool())
    return registry


__all__ = [
    "Tool",
    "ToolRegistry",
    "ToolResult",
    "build_default_registry",
]
