# Harness Project — Coding Task Harness

A lightweight Python CLI and framework that executes an autonomous, LLM-driven agent loop against target codebases. The agent receives a YAML task specification, explores and modifies the codebase using function tools, and evaluates its solution against an independent, deterministic verification command. Every request, response, tool call, and verification result is logged in structured JSONL trace format.

The harness is **provider-neutral** and designed to work with OpenAI-compatible APIs (including Hosted OpenRouter, Groq, Gemini via OpenAI endpoint, or local Ollama).

---

## Key Workflow

The agent operates in a closed-loop iteration cycle until the verification command passes or max iterations are reached:

```
                  ┌─────────────────────────────────────┐
                  │          Task Spec (YAML)           │
                  └──────────────────┬──────────────────┘
                                     │
                                     ▼
               ┌───────────────────────────────────────────┐
               │              LLM Agent Loop               │
               └───────┬───────────────────────────▲───────┘
                       │                           │
         Emit Tool Call│                           │Tool Result
                       ▼                           │
               ┌───────────────────────────┐       │
               │   Tool Execution Engine   ├───────┘
               └──────────────┬────────────┘
                              │
                    No Tool Calls Emitted
                    (Agent Claims Finish)
                              │
                              ▼
               ┌───────────────────────────┐
               │ Independent Verification  │
               │    (e.g., pytest run)     │
               └──────────────┬────────────┘
                              │
                ┌─────────────┴─────────────┐
                │                           │
          Passed (Exit 0)             Failed (Exit != 0)
                │                           │
                ▼                           ▼
        ┌───────────────┐           ┌──────────────────┐
        │ STATUS: SUCCESS│           │ Feed Output Back │
        └───────────────┘           │   to Agent Loop  │
                                    └──────────────────┘
```

1. **LLM Request**: Agent sends conversation history and tool JSON schemas to the model.
2. **Inspect**: Model invokes tools (`list_files`, `search_files`, `read_file`, `git_status`, `git_diff`) to explore the repository.
3. **Test / Diagnose**: Model runs shell commands (`run_command`) to run tests and analyze stack traces.
4. **Edit**: Model modifies source code using find-and-replace (`edit_file`).
5. **Verify**: When the model finishes making tool calls, the harness independently executes the `verification_command` in the target directory. If verification fails, stdout/stderr is returned to the model as feedback to retry.

---

## Project Structure

```
HarnessProject/
├── src/harnessproject/
│   ├── __main__.py       # CLI entry point (argparse)
│   ├── agent.py          # Core agent loop (LLM ↔ tools ↔ verification)
│   ├── config.py         # Provider resolution, model, API key & env loading
│   ├── evaluator.py      # Subprocess verification command runner
│   ├── llm.py            # OpenAI-compatible API client & tool call parser
│   ├── task.py           # YAML task spec parser & validator
│   ├── trace.py          # Structured JSONL event logger
│   └── tools/            # Tool registry & built-in execution tools
│       ├── base.py       # Tool protocol & registry (OpenAI schema export)
│       ├── edit_file.py  # Precise search-and-replace file editor
│       ├── git_tools.py  # Git status & diff utilities
│       ├── list_files.py # Directory structure inspector
│       ├── read_file.py  # Line-numbered file reader
│       ├── run_command.py# Shell command execution with timeout
│       └── search_files.py# Regex pattern search across repository
├── examples/
│   ├── demo_repo/        # Python calculator project with failing test
│   └── task_specs/       # Sample YAML task specifications
├── tests/
│   └── test_harness.py   # Harness unit test suite (no LLM required)
├── plan.md               # Architecture & design document
└── pyproject.toml        # Package manifest and dependencies
```

---

## Available Tools

The agent interacts with the target codebase strictly through function-calling schemas exposed by `ToolRegistry`:

| Tool | Purpose | Key Parameters |
|------|---------|----------------|
| `list_files` | List files and subdirectories | `path` |
| `search_files` | Regex pattern search across codebase | `query`, `path` |
| `read_file` | Read file content with line numbers | `path`, `start_line`, `end_line` |
| `edit_file` | Unique string find-and-replace edit | `path`, `old_string`, `new_string` |
| `run_command` | Execute shell command in target directory | `command` |
| `git_status` | View target repo working tree status | None |
| `git_diff` | View target repo uncommitted changes | `path` |

---

## Provider & Configuration Setup

The harness resolves LLM provider settings automatically via environment variables or CLI flags using the following priority order:

1. `OPENAI_BASE_URL` — Any explicit OpenAI-compatible endpoint (OpenRouter, Groq, Gemini OpenAI endpoint, local vLLM, etc.)
2. `OPENROUTER_BASE_URL` — Explicit OpenRouter endpoint
3. `OPENROUTER_API_KEY` — Automatically targets OpenRouter (`https://openrouter.ai/api/v1`)
4. **Default** — Local Ollama instance (`http://localhost:11434/v1`)

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_BASE_URL` | Base URL for OpenAI-compatible endpoint | `http://localhost:11434/v1` (Ollama) |
| `OPENAI_API_KEY` | Provider API key | `ollama` (dummy placeholder for local) |
| `OPENROUTER_API_KEY` | OpenRouter API key | — |
| `HARNESS_MODEL` | Default model identifier | `qwen/qwen-2.5-coder-7b-instruct` |
| `HARNESS_MAX_ITERATIONS` | Maximum agent turns | `15` |
| `HARNESS_COMMAND_TIMEOUT` | Command timeout in seconds | `60` |

### Provider Configuration Examples

#### Hosted Gemini (via OpenAI-compatible endpoint)
Gemini models support native tool calling and thought signatures through Google's OpenAI-compatible endpoint:

```bash
export OPENAI_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
export OPENAI_API_KEY="your-gemini-api-key"
harness run examples/task_specs/fix_bug_bucket_sort.yaml --model gemini-2.5-flash
```

#### OpenRouter
```bash
export OPENROUTER_API_KEY="sk-or-v1-..."
harness run examples/task_specs/fix_bug.yaml --model qwen/qwen-2.5-coder-7b-instruct
```

#### Local Ollama (Last-Resort Fallback)
```bash
ollama run qwen2.5-coder:7b
harness run examples/task_specs/fix_bug.yaml --model qwen2.5-coder:7b
```

---

## Installation & Testing

### Installation

```bash
uv venv
source .venv/bin/activate
uv pip install -e . pytest
```

### Running Unit Tests

The harness includes 26 unit tests validating task spec parsing, trace logging, configuration resolution, tool registries, file editing algorithms, and evaluator pass/fail mechanics.

```bash
pytest -q
# Output: 26 passed in 0.05s
```

---

## Task Specification Format

Task specifications are defined as simple YAML files:

```yaml
name: fix_bucketsort_bug
description: |
  There is a bug in python_programs/bucketsort.py. The bucketsort function
  does not correctly sort the array. Find the bug by running tests, read the
  source file, fix the function, and verify by running the test suite.
target_dir: /path/to/target/repository
verification_command: pytest python_testcases/test_bucketsort.py
max_iterations: 15
files:
  - python_programs/bucketsort.py
```

---

## Trace & Logging Format

Every session generates an append-only JSONL log under `traces/<task_name>-<timestamp>.jsonl`. Each entry records a discrete event type:

- `harness_start`: Session configuration (`model`, `base_url`, `max_iterations`, `target_dir`).
- `llm_request`: Exact message payload and tools passed to model.
- `llm_response`: Model text output and tool calls emitted.
- `tool_start` / `tool_result`: Tool execution arguments, success flag, and output payload.
- `verification`: Command executed, exit code, stdout, stderr, and pass/fail state.
- `summary`: Final outcome (`success` or `failure`), turn count, and termination reason.

---

## Verified Runs

The harness has been run against both QuixBugs benchmark tasks and a custom-authored task designed to be more representative of real-world bugs (a multi-file, business-logic error spanning discount-stacking rules across `inventory.py` and `orders.py`, rather than a single-line syntax fix like most QuixBugs cases).

| Task | Type | Model | Result |
|---|---|---|---|
| `bucketsort` | QuixBugs | Gemini 2.5 Flash | ✅ Pass (7/7 tests) |
| Order discount stacking | Custom | Llama 3.3 70B (Groq) | ✅ Pass (6/6 tests, 4 turns) |
| QuixBugs task | QuixBugs | Qwen 7B (Ollama, local) | ✅ Pass (6/6 tests, 8 turns) |
| Manual task | Custom | Qwen 7B (Ollama, local) | ✅ Pass (6/6 tests, 8 turns) |

Raw traces for every run are logged under `traces/`.

### A Bug the Harness Itself Surfaced

The first attempt at the discount-stacking task failed repeatedly against a hosted 70B model — not because the model misdiagnosed the bug (it correctly identified the fix on turn 1), but because the agent loop was passing an entire turn's tool calls (e.g. `read_file` + `edit_file`) to the model in a single batch. This meant `edit_file` was constructed against *guessed* file content rather than what `read_file` had just actually returned, causing repeated string-mismatch failures.

Fixed by enforcing exactly one tool call per LLM turn at the runtime level (not relying on prompting alone), since `parallel_tool_calls: false` was not suitable as a provider-neutral solution because support and request validation differ across the OpenAI-compatible endpoints tested. Also fixed: the agent was inventing plausible-looking test-runner commands instead of using the task spec's exact `verification_command`, and a `NO TESTS RAN` result could previously be misread as a passing verification (exit code 0 with zero tests collected).

### Local Models (Ollama)

Small local models (Qwen 7B/14B) were noticeably less reliable at tool-calling than hosted 70B+ models — inconsistent at locating the right files and prone to malformed or misaligned edit calls, even after the sequential-execution fix above. This is consistent with the project's design stance: Ollama is a last-resort fallback, not the primary target for this harness. Provider-agnostic architecture is what made this comparison possible to run at all.

Eval coverage is still small and actively growing.

---

## How to Extend

### Adding a New Tool

1. Create a tool class in `src/harnessproject/tools/` implementing the `Tool` protocol:
   ```python
   class MyTool:
       name = "my_tool"
       description = "Description for the LLM"
       parameters = {
           "type": "object",
           "properties": {"arg": {"type": "string"}},
           "required": ["arg"],
       }

       def run(self, target_dir: Path, arg: str) -> ToolResult:
           return ToolResult(content="result")
   ```
2. Register the tool in `build_default_registry()` inside `src/harnessproject/tools/__init__.py`.

### Adding a New Task Spec

Create a YAML spec in `examples/task_specs/my_task.yaml` defining `name`, `description`, `target_dir`, and `verification_command`. Run with `harness run examples/task_specs/my_task.yaml`.

---

## Current Limitations

- **Single-Agent Architecture**: Operates as a single agent loop without multi-agent consensus or sub-agent delegation.
- **Deterministic Verification**: Relies on command exit code (`0` vs `!= 0`); does not include an LLM evaluator judge.
- **Text Find-and-Replace**: `edit_file` requires unique string matches within the target file.
- **Command Execution Isolation**: `run_command` executes commands on the host with the harness process's permissions; it is not a security sandbox.
