"""Regression test for sequential tool execution and verification command handling."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from harnessproject.agent import Agent
from harnessproject.config import Config
from harnessproject.llm import LLMResponse, ToolCall
from harnessproject.task import TaskSpec
from harnessproject.trace import TraceLogger


class MockLLMClient:
    """Mock LLM Client returning pre-arranged responses across turns."""

    def __init__(self, responses: list[LLMResponse]):
        self.responses = list(responses)
        self.call_count = 0

    def chat(self, messages, tool_schemas=None):
        resp = self.responses[self.call_count]
        self.call_count += 1
        return resp


def test_sequential_tool_execution(tmp_path):
    """Verify that when LLM returns multiple tool calls in one response,
    only 1 tool is executed per turn, followed by returning its result to the LLM.
    """
    sample_file = tmp_path / "sample.txt"
    sample_file.write_text("line 1\nline 2\n")

    config = Config(api_key="dummy", target_dir=tmp_path, max_iterations=5)
    task = TaskSpec(
        name="test_task",
        description="Sequential test",
        target_dir=str(tmp_path),
        verification_command="echo 'ALL PASSED'",
    )
    trace_path = tmp_path / "trace.jsonl"
    trace = TraceLogger(trace_path)

    # Response 1 returns TWO tool calls at once: read_file and edit_file
    resp1 = LLMResponse(
        text="I will read and edit",
        tool_calls=[
            ToolCall(id="call_1", name="read_file", arguments={"path": "sample.txt"}),
            ToolCall(id="call_2", name="edit_file", arguments={"path": "sample.txt", "old_string": "line 1", "new_string": "line ONE"}),
        ],
    )
    # Response 2 is text-only signalling completion
    resp2 = LLMResponse(text="Task is complete!", tool_calls=[])

    mock_llm = MockLLMClient([resp1, resp2])

    agent = Agent(config=config, task=task, trace=trace)
    agent.llm = mock_llm

    success = agent.run()

    assert success
    # Verify that turn 1 executed ONLY call_1 (read_file) and returned to LLM
    # so turn 2 got the completion signal.
    assert mock_llm.call_count == 2

    # Check conversation history structure
    # Msg 0: system
    # Msg 1: user task
    # Msg 2: assistant (with tool_calls containing ONLY call_1)
    # Msg 3: tool result for call_1
    # Msg 4: assistant completion text
    assert agent.messages[2]["role"] == "assistant"
    assert len(agent.messages[2]["tool_calls"]) == 1
    assert agent.messages[2]["tool_calls"][0]["id"] == "call_1"

    assert agent.messages[3]["role"] == "tool"
    assert agent.messages[3]["tool_call_id"] == "call_1"
    assert "line 1" in agent.messages[3]["content"]

    assert agent.messages[4]["role"] == "assistant"
    assert agent.messages[4]["content"] == "Task is complete!"


def test_verification_command_in_system_prompt(tmp_path):
    """Verify that task.verification_command is present in the system prompt."""
    config = Config(api_key="dummy", target_dir=tmp_path)
    task = TaskSpec(
        name="test_prompt",
        description="Prompt test",
        verification_command="pytest tests/test_foo.py",
    )
    trace = TraceLogger(tmp_path / "trace.jsonl")
    agent = Agent(config=config, task=task, trace=trace)
    sys_prompt = agent._build_system_prompt()
    assert "pytest tests/test_foo.py" in sys_prompt


def test_no_tests_ran_fails_verification(tmp_path):
    """Verify that NO TESTS RAN output causes verification to fail even with exit code 0."""
    evaluator = agent = None
    from harnessproject.evaluator import Evaluator
    eval = Evaluator(target_dir=tmp_path)

    # Command that prints 'NO TESTS RAN' with exit code 0
    res = eval.verify("echo 'NO TESTS RAN'")
    assert not res.passed
    assert res.exit_code == 0
    assert "No tests were run" in res.stderr
