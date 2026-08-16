"""Tests for the harness framework — no LLM required."""

import json
import os
import tempfile
from pathlib import Path

import pytest

from harnessproject.config import Config
from harnessproject.evaluator import Evaluator
from harnessproject.task import TaskSpec
from harnessproject.trace import TraceLogger
from harnessproject.tools import ToolRegistry, build_default_registry
from harnessproject.tools.edit_file import EditFileTool
from harnessproject.tools.read_file import ReadFileTool


# ---------------------------------------------------------------------------
# TaskSpec tests
# ---------------------------------------------------------------------------

class TestTaskSpec:
    def test_from_file(self, tmp_path):
        spec_file = tmp_path / "task.yaml"
        spec_file.write_text(
            "name: my_task\n"
            "description: Fix the thing\n"
            "target_dir: /some/path\n"
            "verification_command: pytest -q\n"
            "max_iterations: 20\n"
        )
        spec = TaskSpec.from_file(spec_file)
        assert spec.name == "my_task"
        assert spec.description == "Fix the thing"
        assert spec.target_dir == "/some/path"
        assert spec.verification_command == "pytest -q"
        assert spec.max_iterations == 20

    def test_from_file_defaults(self, tmp_path):
        spec_file = tmp_path / "task.yaml"
        spec_file.write_text(
            "name: minimal\n"
            "description: Do something\n"
        )
        spec = TaskSpec.from_file(spec_file)
        assert spec.target_dir == "."
        assert spec.verification_command == ""
        assert spec.max_iterations is None
        assert spec.files == []
        assert spec.directories == []

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            TaskSpec.from_file("/nonexistent/task.yaml")

    def test_missing_required_key_raises(self, tmp_path):
        spec_file = tmp_path / "task.yaml"
        spec_file.write_text("description: no name here\n")
        with pytest.raises(ValueError, match="missing required keys"):
            TaskSpec.from_file(spec_file)

    def test_resolved_target_dir(self, tmp_path):
        spec = TaskSpec(name="t", description="d", target_dir="examples/demo_repo")
        assert spec.resolved_target_dir() == "examples/demo_repo"
        assert spec.resolved_target_dir(cli_target="/cli/override") == "/cli/override"


# ---------------------------------------------------------------------------
# TraceLogger tests
# ---------------------------------------------------------------------------

class TestTraceLogger:
    def test_log_writes_jsonl(self, tmp_path):
        trace_path = tmp_path / "trace.jsonl"
        with TraceLogger(trace_path) as logger:
            logger.log("event1", turn=1, foo="bar")
            logger.log("event2", turn=2, baz=42)

        lines = trace_path.read_text().strip().splitlines()
        assert len(lines) == 2
        entry1 = json.loads(lines[0])
        assert entry1["type"] == "event1"
        assert entry1["turn"] == 1
        assert entry1["foo"] == "bar"
        assert "timestamp" in entry1

        entry2 = json.loads(lines[1])
        assert entry2["type"] == "event2"
        assert entry2["baz"] == 42

    def test_trace_path_created(self, tmp_path):
        # Even if parent directory doesn't exist, it should be created
        trace_path = tmp_path / "nested" / "deep" / "trace.jsonl"
        with TraceLogger(trace_path) as logger:
            logger.log("test", x=1)

        assert trace_path.exists()


# ---------------------------------------------------------------------------
# Config tests
# ---------------------------------------------------------------------------

class TestConfig:
    def test_from_env_defaults(self, monkeypatch):
        # Ensure no env vars are set that could interfere
        for key in ("OPENAI_BASE_URL", "OPENROUTER_BASE_URL", "OPENAI_API_KEY",
                     "OPENROUTER_API_KEY", "HARNESS_MODEL", "HARNESS_MAX_ITERATIONS",
                     "HARNESS_TARGET_DIR", "HARNESS_COMMAND_TIMEOUT", "HARNESS_VERBOSE"):
            monkeypatch.delenv(key, raising=False)

        config = Config.from_env()
        assert config.model == Config.model
        assert config.base_url == "http://localhost:11434/v1"  # Ollama default
        # The openai SDK rejects an empty api_key, so the Ollama fallback uses
        # a dummy placeholder that is never sent to any endpoint.
        assert config.api_key == "ollama"
        assert config.max_iterations == 15

    def test_openai_base_url_overrides_ollama_default(self, monkeypatch):
        for key in ("OPENAI_BASE_URL", "OPENROUTER_BASE_URL", "OPENAI_API_KEY",
                     "OPENROUTER_API_KEY", "HARNESS_MODEL"):
            monkeypatch.delenv(key, raising=False)

        monkeypatch.setenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        config = Config.from_env()
        assert config.base_url == "https://openrouter.ai/api/v1"
        assert config.api_key == "sk-test"

    def test_overrides(self, monkeypatch):
        for key in ("OPENAI_BASE_URL", "OPENROUTER_BASE_URL", "OPENAI_API_KEY",
                     "OPENROUTER_API_KEY", "HARNESS_MODEL"):
            monkeypatch.delenv(key, raising=False)

        config = Config.from_env(
            model="test-model",
            base_url="http://localhost:8080/v1",
            api_key="secret",
            max_iterations=5,
        )
        assert config.model == "test-model"
        assert config.base_url == "http://localhost:8080/v1"
        assert config.api_key == "secret"
        assert config.max_iterations == 5

    def test_trace_file_path(self, tmp_path):
        config = Config(trace_path=str(tmp_path / "trace.jsonl"))
        p = config.trace_file_path("my task!")
        assert p == tmp_path / "trace.jsonl"


# ---------------------------------------------------------------------------
# Tool tests
# ---------------------------------------------------------------------------

class TestReadFileTool:
    def test_read_file_content(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("line1\nline2\nline3\n")
        tool = ReadFileTool()
        result = tool.run(tmp_path, path="test.txt")
        assert result.success
        assert "line1" in result.content
        assert "line2" in result.content
        assert "1\tline1" in result.content  # line number prefix

    def test_read_file_range(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("line1\nline2\nline3\nline4\nline5\n")
        tool = ReadFileTool()
        result = tool.run(tmp_path, path="test.txt", start_line=2, end_line=4)
        assert result.success
        assert "line2" in result.content
        assert "line4" in result.content
        assert "line1" not in result.content
        assert "line5" not in result.content

    def test_read_missing_file(self, tmp_path):
        tool = ReadFileTool()
        result = tool.run(tmp_path, path="nonexistent.txt")
        assert not result.success
        assert "not found" in result.error.lower()


class TestEditFileTool:
    def test_edit_replaces_string(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("hello world\nfoo bar\n")
        tool = EditFileTool()
        result = tool.run(tmp_path, path="test.txt", old_string="foo bar", new_string="foo baz")
        assert result.success
        content = f.read_text()
        assert "foo baz" in content
        assert "foo bar" not in content

    def test_edit_missing_string_fails(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("hello world\n")
        tool = EditFileTool()
        result = tool.run(tmp_path, path="test.txt", old_string="not here", new_string="replacement")
        assert not result.success
        assert "not found" in result.error.lower()

    def test_edit_non_unique_fails(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("repeat repeat\n")
        tool = EditFileTool()
        result = tool.run(tmp_path, path="test.txt", old_string="repeat", new_string="x")
        assert not result.success


class TestToolRegistry:
    def test_build_default_registry(self):
        registry = build_default_registry()
        names = [t.name for t in registry.tools]
        assert "read_file" in names
        assert "edit_file" in names
        assert "run_command" in names
        assert "list_files" in names
        assert "search_files" in names
        assert "git_status" in names
        assert "git_diff" in names

    def test_to_function_schemas(self):
        registry = build_default_registry()
        schemas = registry.to_function_schemas()
        assert len(schemas) == 7  # all tools
        for schema in schemas:
            assert schema["type"] == "function"
            assert "name" in schema["function"]
            assert "description" in schema["function"]
            assert "parameters" in schema["function"]


# ---------------------------------------------------------------------------
# Evaluator tests
# ---------------------------------------------------------------------------

class TestEvaluator:
    def test_verify_pass(self, tmp_path):
        evaluator = Evaluator(target_dir=tmp_path)
        result = evaluator.verify("true")  # `true` always exits 0
        assert result.passed
        assert result.exit_code == 0

    def test_verify_fail(self, tmp_path):
        evaluator = Evaluator(target_dir=tmp_path)
        result = evaluator.verify("false")  # `false` exits 1
        assert not result.passed
        assert result.exit_code == 1

    def test_verify_empty_command(self, tmp_path):
        evaluator = Evaluator(target_dir=tmp_path)
        result = evaluator.verify("")
        assert result.passed

    def test_verify_captures_output(self, tmp_path):
        evaluator = Evaluator(target_dir=tmp_path)
        result = evaluator.verify("echo hello")
        assert result.passed
        assert "hello" in result.stdout
