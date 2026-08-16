"""Base tool interface and registry.

Each tool is a small class with a name, JSON-schema parameters, and a `run` method.
The agent exposes all registered tools to the LLM via OpenAI-compatible function-calling
(the shared wire format used by OpenRouter, Groq, Gemini, and Ollama).
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


@dataclass
class ToolResult:
    """Result of a tool invocation — stringified for the LLM context."""

    content: str
    success: bool = True
    error: str | None = None


class Tool(Protocol):
    """Protocol that every tool implements."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema

    def run(self, target_dir: str | Path, **kwargs: Any) -> ToolResult:
        """Execute the tool. Returns a ToolResult."""
        ...


class ToolRegistry:
    """Holds all available tools and converts them to OpenAI-compatible function schemas."""

    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    @property
    def tools(self) -> list[Tool]:
        return list(self._tools.values())

    def to_function_schemas(self) -> list[dict[str, Any]]:
        """Return tools in OpenAI-compatible function-calling format.

        The envelope shape ({"type": "function", "function": {name, description, parameters}})
        is the shared spec used by OpenRouter, Groq, Gemini, and Ollama.
        """
        schemas = []
        for tool in self._tools.values():
            schema = {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            schemas.append(schema)
        return schemas

    def execute(self, name: str, target_dir: str | Path, arguments: dict[str, Any]) -> ToolResult:
        """Execute a tool by name with parsed arguments."""
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(
                content=f"Tool '{name}' not found.",
                success=False,
                error=f"Unknown tool: {name}",
            )
        try:
            # Coerce argument types to match the tool's expected signature
            sig = inspect.signature(tool.run)
            kwargs: dict[str, Any] = {}
            for param_name, param in sig.parameters.items():
                if param_name == "target_dir":
                    kwargs["target_dir"] = target_dir
                    continue
                if param_name in arguments:
                    val = arguments[param_name]
                    # If the parameter has a type annotation, coerce
                    if param.annotation is not inspect.Parameter.empty and val is not None:
                        kwargs[param_name] = _coerce(val, param.annotation)
                    else:
                        kwargs[param_name] = val
            result = tool.run(**kwargs)
            return result if isinstance(result, ToolResult) else ToolResult(content=str(result))
        except Exception as exc:
            return ToolResult(content="", success=False, error=str(exc))


def _coerce(value: Any, annotation: Any) -> Any:
    """Coerce a value to the annotated type."""
    if annotation is Path:
        return Path(value)
    if annotation is bool:
        return bool(value)
    if annotation is int:
        return int(value)
    if annotation is float:
        return float(value)
    return value
