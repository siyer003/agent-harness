"""LLM client — wraps the OpenAI SDK for function calling.

Works with any OpenAI-compatible Chat Completions endpoint:
OpenRouter, Groq, Gemini (via https://generativelanguage.googleapis.com/v1beta/openai/),
and Ollama (last-resort local fallback).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any
import uuid
import re

from openai import OpenAI

@dataclass
class ToolCall:
    """Provider-independent representation of a tool call."""

    id: str
    name: str
    arguments: dict[str, Any]
    
@dataclass
class LLMResponse:
    """Parsed response from the LLM."""

    text: str
    tool_calls: list[ToolCall] | None = None
    raw_message: dict[str, Any] | None = None

    @property
    def has_tool_calls(self) -> bool:
        return self.tool_calls is not None and len(self.tool_calls) > 0

class LLMClient:
    """OpenAI-compatible client with function calling support."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 60):
        self.model = model
        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout,
            http_client=None,  # default
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tool_schemas: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        """Send a chat request and parse the response.

        Args:
            messages: Full conversation history as OpenAI message dicts.
            tool_schemas: Function schemas to pass for tool calling.

        Returns:
            LLMResponse with text and/or tool calls.
        """
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 4096,
            "temperature": 0.1,
        }
        if tool_schemas:
            kwargs["tools"] = tool_schemas
            kwargs["tool_choice"] = "auto"

        response = self._client.chat.completions.create(**kwargs)
        msg: Any = response.choices[0].message
        print("CONTENT:", msg.content)
        print("TOOL_CALLS:", msg.tool_calls)

        # Helper to dump raw message dict while stripping None fields if needed
        raw_msg: dict[str, Any] | None = None
        if hasattr(msg, "model_dump"):
            raw_msg = msg.model_dump(exclude_none=True)
        elif isinstance(msg, dict):
            raw_msg = msg

        # Preferred path: provider returned native tool calls.
        native_calls = self._parse_native_tool_calls(msg)

        if native_calls:
            return LLMResponse(
                text=msg.content or "",
                tool_calls=native_calls,
                raw_message=raw_msg,
            )
        tool_names = {
            schema["function"]["name"]
        for schema in (tool_schemas or [])
        }

        # Fallback: model emitted a JSON tool call as text.
        text_call = self._parse_text_tool_call(msg.content, tool_names)

        if text_call:
            return LLMResponse(
                text="",
                tool_calls=[text_call],
                raw_message=raw_msg,
            )

        # Normal text response.
        return LLMResponse(
            text=msg.content or "",
            tool_calls=[],
            raw_message=raw_msg,
        )
        # return LLMResponse(
        #     text=msg.content or "",
        #     tool_calls=msg.tool_calls,
        # )

    def _parse_native_tool_calls(
        self,
        msg: Any,
    ) -> list[ToolCall]:
        """Convert provider-native tool calls into our internal format.

        Uses duck-typing rather than isinstance checks so any OpenAI-compatible
        provider (OpenRouter, Groq, Gemini, Ollama) is handled correctly
        regardless of the exact SDK object type returned.
        """

        if not msg.tool_calls:
            return []

        calls: list[ToolCall] = []

        for call in msg.tool_calls:
            fn = getattr(call, "function", None)
            if fn is None:
                continue
            name = getattr(fn, "name", None)
            raw_args = getattr(fn, "arguments", None)
            if not isinstance(name, str):
                continue
            try:
                arguments = json.loads(raw_args) if raw_args else {}
            except (json.JSONDecodeError, TypeError):
                arguments = {}

            calls.append(
                ToolCall(
                    id=call.id,
                    name=name,
                    arguments=arguments,
                )
            )

        return calls

    def _parse_text_tool_call(
        self,
        content: str | None,
        tool_names: set[str],
    ) -> ToolCall | None:
        """Extract a tool call emitted as assistant text.

        Supports models that emit:
        1. Pure JSON
        2. JSON inside a Markdown code fence
        3. JSON embedded inside surrounding prose

        Native provider tool calls should always be preferred before this
        fallback is attempted.
        """

        if not content:
            return None

        candidates: list[str] = []

        # 1. Entire response may itself be JSON.
        candidates.append(content.strip())

        # 2. Extract Markdown fenced blocks.
        fence_pattern = r"```(?:json)?\s*(.*?)\s*```"

        for match in re.findall(fence_pattern, content, flags=re.DOTALL | re.IGNORECASE):
            candidates.append(match.strip())

        # 3. Find JSON objects embedded in surrounding prose.
        decoder = json.JSONDecoder()

        for index, char in enumerate(content):
            if char != "{":
                continue

            try:
                _, end = decoder.raw_decode(content[index:])
                candidates.append(content[index:index + end])
            except json.JSONDecodeError:
                continue

        # Try each candidate.
        for candidate in candidates:
            try:
                data = json.loads(candidate)
            except json.JSONDecodeError:
                continue

            if not isinstance(data, dict):
                continue

            name = data.get("name")
            arguments = data.get("arguments")

            if not isinstance(name, str):
                continue

            if not isinstance(arguments, dict):
                continue

            # Only accept tools that the harness actually exposes.
            if name not in tool_names:
                continue

            return ToolCall(
                id=f"text-tool-{uuid.uuid4().hex}",
                name=name,
                arguments=arguments,
            )

        return None