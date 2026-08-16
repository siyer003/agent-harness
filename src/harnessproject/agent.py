"""Core agent loop — LLM ↔ tools ↔ verification.

The agent maintains a conversation history in OpenAI-compatible Chat Completions
format (the shared wire spec supported by OpenRouter, Groq, Gemini, and Ollama).
After each LLM response that does NOT contain tool calls (i.e. the LLM
believes it is done), the harness independently runs the verification
command. If it fails, the error is fed back into the conversation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import Config
from .evaluator import Evaluator, VerificationResult
from .llm import LLMClient, LLMResponse
from .task import TaskSpec
from .tools import ToolRegistry
from .trace import TraceLogger


SYSTEM_PROMPT = """You are an autonomous coding agent. Your job is to complete the task described by the user by inspecting and modifying files in the target codebase.

You have access to the following tools:
- list_files: List files and directories in a path
- search_files: Search for a regex pattern across files
- read_file: Read file contents (optionally a line range)
- edit_file: Find-and-replace edit within a file
- run_command: Execute a shell command in the target directory
- git_status: Show git working tree status
- git_diff: Show git diff of uncommitted changes

Workflow:
1. First, explore the codebase to understand its structure.
2. Identify the problem or feature gap from the task description.
3. Make changes using edit_file (and run_command for building/testing).
4. When you believe the task is complete, stop making tool calls — the system will then run verification automatically.

Guidelines:
- Read the file paths carefully for context before reading or editing files.
- Always verify your edits before considering a step complete.
- If a test fails, read the error output, fix the issue, and re-test.
- Be thorough: read relevant files fully before editing.
- Output at most ONE tool call per response turn. Wait for tool results before making dependent calls.
- The verification runs independently of your confidence — make sure it actually passes.
- Do not create tests or change the intended behavior of existing code unless explicitly instructed.
- Read the task description carefully and follow it exactly.

When edit_file reports that old_string occurs multiple times:
- Do not retry the exact same edit.
- Use more surrounding context in old_string, or use start_line/end_line to target the correct occurrence.
- Never repeat an identical failed tool call.
"""


def _build_tool_message(tool_name: str, result_str: str) -> dict[str, Any]:
    """Convert a tool result string into an OpenAI tool message."""
    return {
        "role": "tool",
        "content": result_str,
    }


class Agent:
    """The agent loop that drives an LLM to complete a task."""

    def __init__(
        self,
        config: Config,
        task: TaskSpec,
        trace: TraceLogger,
        registry: ToolRegistry | None = None,
    ):
        self.config = config
        self.task = task
        self.trace = trace
        self.registry = registry or _default_registry()
        self.llm = LLMClient(
            base_url=config.base_url,
            api_key=config.api_key,
            model=config.model,
        )
        self.evaluator = Evaluator(target_dir=config.target_dir, timeout=config.command_timeout)
        self.messages: list[dict[str, Any]] = []
        self.turn = 0

    def run(self) -> bool:
        """Execute the agent loop. Returns True if the task succeeded."""
        # Initialize conversation
        self.messages.append({"role": "system", "content": self._build_system_prompt()})
        self.messages.append({"role": "user", "content": self.task.description})

        max_iters = self.config.max_iterations
        success = False

        while self.turn < max_iters:
            self.turn += 1
            tool_schemas = self.registry.to_function_schemas()

            # Log the request
            self.trace.log(
                "llm_request",
                turn=self.turn,
                model=self.config.model,
                messages=self.messages,
            )

            # Get LLM response
            response = self.llm.chat(self.messages, tool_schemas)

            # Log the response
            tool_calls_json = None
            if response.tool_calls:
                tool_calls_json = [
                    {
                        "id": tc.id,
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments) if json.dumps(tc.arguments) else {},
                    }
                    for tc in response.tool_calls
                ]

            self.trace.log(
                "llm_response",
                turn=self.turn,
                text=response.text,
                tool_calls=tool_calls_json,
            )

            if self.config.verbose:
                print(f"\n[turn {self.turn}] LLM response: {response.text}")
                if tool_calls_json:
                    for tc in tool_calls_json:
                        print(f"  → tool call: {tc['name']}({tc['arguments']})")

            # Add assistant message to history and execute only the first tool call sequentially if any
            if response.tool_calls:
                first_call = response.tool_calls[0]
                if response.raw_message:
                    assistant_msg: dict[str, Any] = dict(response.raw_message)
                    if "role" not in assistant_msg:
                        assistant_msg["role"] = "assistant"
                    if "tool_calls" in assistant_msg and assistant_msg["tool_calls"]:
                        assistant_msg["tool_calls"] = assistant_msg["tool_calls"][:1]
                else:
                    assistant_msg = {
                        "role": "assistant",
                        "content": response.text,
                        "tool_calls": [
                            {
                                "id": first_call.id,
                                "type": "function",
                                "function": {
                                    "name": first_call.name,
                                    "arguments": json.dumps(first_call.arguments),
                                },
                            }
                        ],
                    }
                self.messages.append(assistant_msg)
                self._execute_tool(first_call)
                # Loop back to let the LLM see the result of this single tool execution
                continue

            # No tool calls in response — preserve assistant text message
            if response.raw_message:
                assistant_msg = dict(response.raw_message)
                if "role" not in assistant_msg:
                    assistant_msg["role"] = "assistant"
            else:
                assistant_msg = {"role": "assistant", "content": response.text}
            self.messages.append(assistant_msg)
            # Empty response does NOT mean the task is complete.
            if not response.text.strip():
                if self.config.verbose:
                    print("  ⚠️ Empty LLM response — asking model to continue")

                self.messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Continue working on the task. Your previous response was empty. "
                            "Inspect the code, make the necessary changes using the available "
                            "tools, and run the tests. Do not stop until the task is complete."
                        ),
                    }
                )
                continue
            # No tool calls → LLM says it's done → run verification
            verification = self._verify()
            success = verification.passed

            if self.config.verbose:
                print(f"\n[verification] passed={success}, exit_code={verification.exit_code}")
                if verification.stdout:
                    print(f"[verification stdout]\n{verification.stdout}")

                if verification.stderr:
                    print(f"[verification stderr]\n{verification.stderr}")
                    
            if success:
                self.trace.log(
                    "summary",
                    status="success",
                    total_turns=self.turn,
                    verification_command=self.task.verification_command,
                    verification_exit_code=verification.exit_code,
                )
                return True

            # Verification failed — feed the error back and keep going
            feedback = self._build_verification_feedback(verification)
            self.messages.append({"role": "user", "content": feedback})

        # Exhausted iterations
        self.trace.log(
            "summary",
            status="failure",
            total_turns=self.turn,
            reason="max_iterations_reached",
            verification_command=self.task.verification_command,
        )
        return False

    def _build_system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT
        if self.task.verification_command:
            prompt += f"\nVerification command for this task: {self.task.verification_command}\n"
        if self.task.files:
            prompt += f"\nFocus on these files: {', '.join(self.task.files)}\n"
        if self.task.directories:
            prompt += f"\nFocus on these directories: {', '.join(self.task.directories)}\n"
        return prompt

    def _execute_tool(self, tc: Any) -> None:
        """Execute a single tool call and log + append result to history."""
        # tool_name = tc.function.name
        # try:
        #     args = json.loads(tc.function.arguments) if tc.function.arguments else {}
        # except json.JSONDecodeError:
        #     args = {}
        tool_name = tc.name
        args = tc.arguments
        
        self.trace.log(
            "tool_start",
            turn=self.turn,
            tool=tool_name,
            args=args,
        )

        result = self.registry.execute(tool_name, self.config.target_dir, args)

        result_str = result.content if result.content else (result.error or "No result")
        if not result.success and result.error:
            result_str = f"Tool failed: {result.error}"

        self.trace.log(
            "tool_result",
            turn=self.turn,
            tool=tool_name,
            success=result.success,
            result=result_str,
        )

        if self.config.verbose:
            status = "✅" if result.success else "❌"
            print(f"  {status} {tool_name}: {result_str[:200]}")

        # Append tool result using the standard OpenAI-compatible tool-result
        # message format (role: "tool" + tool_call_id), which is the shared
        # wire spec for OpenRouter, Groq, Gemini, and Ollama.
        self.messages.append(
            {
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result_str,
            }
        )

    def _verify(self) -> VerificationResult:
        """Run the verification command and log the result."""
        result = self.evaluator.verify(self.task.verification_command)
        self.trace.log(
            "verification",
            turn=self.turn,
            command=self.task.verification_command,
            exit_code=result.exit_code,
            stdout=result.stdout[:2000],
            stderr=result.stderr[:2000],
            passed=result.passed,
        )
        return result

    def _build_verification_feedback(self, result: VerificationResult) -> str:
        """Build a user message telling the LLM that verification failed."""
        msg = (
            f"Verification failed (exit code {result.exit_code}).\n"
            f"Command: {result.command}\n"
        )
        if result.stdout:
            msg += f"stdout:\n{result.stdout[:3000]}\n"
        if result.stderr:
            msg += f"stderr:\n{result.stderr[:3000]}\n"
        msg += "\nFix the issues and try again. Remember to only make tool calls when you need to act — "
        msg += "stop with a text response when you believe the task is complete so verification can run again."
        return msg


def _default_registry() -> ToolRegistry:
    from .tools import build_default_registry

    return build_default_registry()
