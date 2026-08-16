# Coding Task Harness — Implementation Plan

## Context

Build a **simple Python CLI/framework** that runs an LLM-driven agent loop against a target codebase, guided by a YAML task spec, and verifies the result deterministically. The agent uses **function calling** over a small set of tools; every action is logged to a **JSONL trace file**. No Claude Code, no MCP, no databases, no web UI, no multi-agent system.

**Key design decisions (from user):**
- **Architecture:** Simple Python CLI/framework.
- **Agent:** Custom Python agent loop using a free model via OpenRouter or Ollama.
- **Tasks:** YAML task specs with a description and verification command.
- **Tools:** list/search files, read_file, edit_file, run_command, optionally git status/diff.
- **Evaluation:** Deterministic verification commands run independently by the harness (no LLM judge in v1).
- **Traceability:** JSONL logs of agent/tool actions, arguments, results, timestamps.
- **Iteration:** Agent inspects → modifies → runs verification → gets failures → retries, with a configurable iteration limit.
- **Scope:** Generic design; Python/pytest for the initial demo.

## Architecture

```
harnessproject/         (the harness tool itself — a pip-installable Python package)
├── src/harnessproject/
│   ├── __init__.py
│   ├── __main__.py     CLI entry point (argparse)
│   ├── config.py       Dataclass config: model, base URL, api key, max_iterations, trace path
│   ├── llm.py          OpenAI-compatible client wrapper (OpenRouter / Ollama)
│   ├── task.py         TaskSpec model — parse & validate YAML task specs
│   ├── trace.py        JSONL trace logger — one event per line
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── base.py     Tool interface + registry
│   │   ├── list_files.py
│   │   ├── search_files.py
│   │   ├── read_file.py
│   │   ├── edit_file.py
│   │   ├── run_command.py
│   │   └── git_tools.py   (git_status, git_diff)
│   ├── agent.py        Core agent loop: LLM ↔ tools ↔ verification
│   └── evaluator.py    Runs the verification command, parses result, returns pass/fail
├── examples/
│   ├── task_specs/
│   │   └── fix_bug.yaml   Sample YAML task spec
│   └── demo_repo/         Minimal Python project with a failing test to fix
└── tests/
    └── test_harness.py   Tests for the harness itself
```

### How it works (runtime flow)

1. **Parse args** — `harness run <task_spec.yaml> [--target <repo_dir>] [options]`
2. **Load task spec** (YAML → `TaskSpec`); load config (env / CLI flags / defaults).
3. **Initialize trace logger** — opens `<task_name>-<timestamp>.jsonl` (or a configured path).
4. **Discover tools** — build a tool registry; each tool exposes a JSON schema for function calling.
5. **Agent loop** (repeats up to `max_iterations`):
   a. Send system prompt + task description + accumulated conversation history to the LLM.
   b. LLM returns either:
      - **Tool call(s)** → execute each via the tool registry, log to JSONL, append results as tool-response messages to history.
      - **Final text answer** → agent believes the task is done.
   c. **When the LLM produces no tool calls** (i.e. thinks it's done), run the `verification` command in the target repo.
   d. Log verification result (command, exit code, stdout/stderr) to JSONL.
   e. If verification passes → **SUCCESS**, stop.
   f. If verification fails → append a `user` message to the LLM history: `"Verification failed. Exit code: N. stdout: ... stderr: ..."`. Loop back to (a).
6. **If max_iterations reached** without success → report FAILURE, write final summary to JSONL and stdout.

### Trace format (JSONL)

Every line is a JSON object with a `type` field:

| Type | Fields |
|------|--------|
| `harness_start` | `task_name`, `target_dir`, `model`, `base_url`, `max_iterations` |
| `llm_request` | `turn`, `model`, `messages` (full conversation sent) |
| `llm_response` | `turn`, `text`, `tool_calls` |
| `tool_start` | `turn`, `tool`, `args` |
| `tool_result` | `turn`, `tool`, `success`, `result` |
| `verification` | `turn`, `command`, `exit_code`, `stdout`, `stderr`, `passed` |
| `summary` | `timestamp`, `status` (success/failure), `total_turns` |

### Tool design

Each tool is a small class with:
- `name`: string used in function-calling payload.
- `description`: shown to the LLM.
- `parameters`: JSON Schema.
- `run(args, target_dir) -> ToolResult`: returns a `ToolResult` (content, success, error).

Tools work relative to a `--target` directory (the codebase to modify).

### LLM client (provider-neutral)

- Uses `openai` Python SDK — works with **any** OpenAI-compatible API (Ollama, OpenRouter, local vLLM, RunPod, etc.).
- **Default provider: Ollama** at `http://localhost:11434/v1` (no API key needed).
- Provider resolution priority:
  1. `OPENAI_BASE_URL` — any OpenAI-compatible endpoint
  2. `OPENROUTER_BASE_URL` — OpenRouter
  3. Default — Ollama `http://localhost:11434/v1`
- Default model: `qwen2.5-coder:7b` (Ollama naming convention).
- **Function calling is required** — the agent depends on the LLM emitting tool calls.
- If the model doesn't support function calling, the harness will surface a clear error.

## Phased Implementation Plan

### Phase 1 — Core infrastructure & CLI
- `pyproject.toml`: add deps `openai`, `pyyaml`.
- `config.py`: `Config` dataclass (model, base_url, api_key, max_iterations, target_dir, trace_path, command_timeout, verbose). Load from env vars.
- `task.py`: `TaskSpec` dataclass — `name`, `description`, `target_dir`, `verification_command`, plus optional `max_iterations`, `files`, `directories`.
- `trace.py`: `TraceLogger` class — opens JSONL file, has typed `log(type, **fields)` method.
- `__main__.py`: argparse CLI — `harness run <spec>`. Wire config + task loading.

### Phase 2 — Tool framework
- `tools/base.py`: `Tool` protocol, `ToolResult` dataclass, `ToolRegistry` with `to_function_schemas()` and `execute()`.
- Implement all 7 tools: `list_files`, `search_files`, `read_file`, `edit_file`, `run_command`, `git_status`, `git_diff`.
- `edit_file` does string-based search-and-replace (unique match required).
- `run_command` executes in `target_dir` with a timeout and captures stdout/stderr/exit code.

### Phase 3 — LLM client & agent loop
- `llm.py`: `LLMClient` class — wraps `openai.OpenAI`, exposes `chat(messages, tool_schemas)` returning `LLMResponse` (text + tool_calls).
- `agent.py`: `Agent` class — owns loop logic. Holds messages list. Calls `TraceLogger` + `Evaluator`. Feeds verification failures back as user messages.

### Phase 4 — Evaluator & success detection
- `evaluator.py`: `Evaluator` class — runs `verification_command` via subprocess, returns `VerificationResult` (passed: bool, exit_code, stdout, stderr).
- Integration: after each non-tool-call LLM response, run evaluator; on success stop; on failure feed error back.

### Phase 5 — Demo & examples
- `examples/demo_repo/`: calculator package with a `multiply` bug + pytest tests.
- `examples/task_specs/fix_bug.yaml`: spec pointing at the demo repo, `verification_command: "pytest -q"`.
- `tests/test_harness.py`: 23 unit tests — task spec parsing, trace logger, config, tool registry, edit_file logic, evaluator pass/fail.

## Verification (end-to-end)

```bash
# 1. Install harness in editable mode
cd /Users/zoro/HarnessProject && uv venv && source .venv/bin/activate && uv pip install -e . pytest

# 2. Run unit tests
python -m pytest tests/ -v

# 3. Start Ollama locally and run (no API key needed)
ollama run qwen2.5-coder:7b  # first time: pulls the model
harness run examples/task_specs/fix_bug.yaml --verbose

# 3b. Alternatively, use OpenRouter
harness run examples/task_specs/fix_bug.yaml \
  --base-url https://openrouter.ai/api/v1 \
  --api-key sk-or-... \
  --model qwen/qwen-2.5-coder-7b-instruct

# 4. Inspect the trace
cat traces/fix_multiply_bug-*.jsonl | jq .
```

**Expected outcome:** The agent reads the demo repo, finds the bug via the failing test output, edits `math_utils.py`, re-runs `pytest`, succeeds, and the harness prints `STATUS: success` with a JSONL trace on disk.
