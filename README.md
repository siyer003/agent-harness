# Harness Project — Coding Task Harness

A simple Python CLI framework that runs an LLM-driven agent loop against a target codebase, guided by a YAML task spec, and verifies the result deterministically via a command. Every action is logged to a JSONL trace file. The harness is **provider-neutral** — it talks to any OpenAI-compatible API, with **Ollama as the default** (no API key needed).

## Architecture

```
harnessproject/
├── src/harnessproject/
│   ├── config.py          — Config (model, base_url, api_key, max_iterations, etc.)
│   ├── task.py            — TaskSpec (YAML parser)
│   ├── trace.py           — TraceLogger (JSONL)
│   ├── llm.py             — LLMClient (OpenAI-compatible)
│   ├── evaluator.py       — Evaluator (runs verification command)
│   ├── agent.py           — Agent (core loop: LLM ↔ tools ↔ verification)
│   └── tools/             — Tool registry + 7 built-in tools
│       ├── list_files     — List directory contents
│       ├── search_files   — Regex search across files
│       ├── read_file      — Read file with optional line range
│       ├── edit_file      — Find-and-replace edit
│       ├── run_command    — Execute shell command
│       ├── git_status     — Git working tree status
│       └── git_diff       — Git diff of changes
├── examples/
│   ├── demo_repo/         — Minimal Python project with a bug to fix
│   └── task_specs/        — YAML task specifications
└── tests/
    └── test_harness.py    — Tests (no LLM required)
```

## Installation

```bash
uv venv
source .venv/bin/activate
uv pip install -e . pytest
```

## Usage

### Option A — Local Ollama (default, no API key needed)

```bash
# Start Ollama locally (it serves on http://localhost:11434/v1)
ollama run qwen2.5-coder:7b

# Run the harness — no flags needed, it auto-discovers Ollama
harness run examples/task_specs/fix_bug.yaml --verbose
```

### Option B — OpenRouter (cloud)

```bash
harness run examples/task_specs/fix_bug.yaml \
  --base-url https://openrouter.ai/api/v1 \
  --api-key sk-or-... \
  --model qwen/qwen-2.5-coder-7b-instruct \
  --verbose
```

### Environment variables

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_BASE_URL` | OpenAI-compatible API endpoint | `http://localhost:11434/v1` (Ollama) |
| `OPENAI_API_KEY` | API key (not needed for local Ollama) | — |
| `HARNESS_MODEL` | Model name (Ollama pulls by name) | `qwen2.5-coder:7b` |
| `HARNESS_MAX_ITERATIONS` | Max agent iterations | `15` |
| `HARNESS_TARGET_DIR` | Default target directory | `.` |
| `OPENROUTER_BASE_URL` | OpenRouter endpoint (fallback) | — |
| `OPENROUTER_API_KEY` | OpenRouter API key (fallback) | — |

### Task spec format

```yaml
name: fix_multiply_bug          # short identifier (used in trace filename)
description: |                   # natural-language task description for the LLM
  Fix the bug in math_utils.py...
target_dir: examples/demo_repo  # codebase to work on
verification_command: pytest -q # run after each LLM turn; must exit 0 for success
max_iterations: 15              # optional override of CLI default
files: [calculator/math_utils.py]  # optional hints for the LLM
```

### Trace files

After each run, a JSONL trace is written to `traces/<task_name>-<timestamp>.jsonl`. Events include:

- `harness_start` — session metadata
- `llm_request` — full conversation sent to the LLM
- `llm_response` — text response + tool calls
- `tool_start` / `tool_result` — each tool invocation
- `verification` — verification command result
- `summary` — final status (success/failure)
