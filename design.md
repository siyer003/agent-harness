# Architecture & Design Decisions

This document outlines the key architectural choices and deliberate design trade-offs governing the **HarnessProject** agent system.

---

## 1. OpenAI-Compatible Client vs. Provider Adapter Layer
* **Choice:** The client (`LLMClient` in [`src/harnessproject/llm.py`](file:///Users/zoro/HarnessProject/src/harnessproject/llm.py)) is a thin wrapper around the official `openai.OpenAI` SDK that relies on duck-typed response parsing (`getattr(call, "function", None)`) rather than rigid `isinstance` checks against OpenAI SDK classes.
* **Trade-off & Rationale:** The target providers—OpenRouter, Groq, Gemini (via `/v1beta/openai/`), and Ollama—all speak the OpenAI Chat Completions wire format. Building a custom provider-adapter abstraction layer would add complexity without tangible benefit for this target set. Duck-typing tolerates minor payload variations across vendors while keeping the core client provider-neutral.

---

## 2. Sequential Tool Execution at Runtime (Client-Side Truncation)
* **Choice:** Single-tool execution per turn is enforced in [`Agent.run()`](file:///Users/zoro/HarnessProject/src/harnessproject/agent.py) by taking `response.tool_calls[0]`, executing it, recording its result, and immediately re-invoking the model.
* **Trade-off & Rationale:** Passing `parallel_tool_calls: false` in request bodies fails because endpoints like Gemini (`/v1beta/openai/`) and Ollama reject `parallel_tool_calls` as an unrecognized field (returning HTTP 400 errors). Truncating tool calls client-side guarantees single-tool execution without sending non-standard API parameters to strict endpoints.

---

## 3. Deterministic Verification vs. LLM-as-a-Judge
* **Choice:** Verification (`Evaluator` in [`src/harnessproject/evaluator.py`](file:///Users/zoro/HarnessProject/src/harnessproject/evaluator.py)) is purely deterministic, running `task.verification_command` via subprocess and inspecting exit codes and output streams for zero-tests-executed patterns (e.g., `"no tests ran"`, `"collected 0 items"`).
* **Trade-off & Rationale:** LLM-as-a-judge evaluators introduce non-determinism, latency, and extra API costs. Deterministic test suites provide an objective, instant, and reliable ground truth when an explicit pass/fail command exists.

---

## 4. Exact Text Find-and-Replace Editing (`old_string` / `new_string`)
* **Choice:** Code modification (`EditFileTool` in [`src/harnessproject/tools/edit_file.py`](file:///Users/zoro/HarnessProject/src/harnessproject/tools/edit_file.py)) uses exact find-and-replace strings bounded by optional line ranges (`start_line`/`end_line`). The tool requires exact uniqueness (`count == 1`) and fails loudly if string occurrences are ambiguous.
* **Trade-off & Rationale:** Unlike diff/patch tools, exact find-and-replace requires no complex patch parsing and avoids silent misapplications. It forces the model to read files thoroughly and provide sufficient surrounding context to disambiguate edits.

---

## 5. Ollama as a Last-Resort Local Fallback
* **Choice:** Local models via Ollama (`http://localhost:11434/v1`) are treated as the lowest-priority option in [`Config.from_env()`](file:///Users/zoro/HarnessProject/src/harnessproject/config.py) resolution chain.
* **Trade-off & Rationale:** Smaller local models (e.g., 7B–14B) are less reliable at complex multi-turn tool calling than 70B+ hosted models. Treating Ollama as a fallback rather than a primary target prevents degrading prompt structures or tool schemas to accommodate the lowest-common-denominator model.

---

## 6. Dual-Path Tool Parsing (Native + Text-JSON Fallback)
* **Choice:** [`LLMClient.chat()`](file:///Users/zoro/HarnessProject/src/harnessproject/llm.py) attempts native tool parsing first, but falls back to scanning assistant text (`_parse_text_tool_call`) for raw JSON, Markdown fences (` ```json `), or embedded JSON objects.
* **Trade-off & Rationale:** Some models emit function calls as text JSON within markdown code blocks instead of native tool-call payload fields. The text fallback recovers these execution attempts seamlessly.

---

## 7. Provider Metadata & `thought_signature` Preservation (`raw_message`)
* **Choice:** `LLMClient` captures `raw_message` dicts (`msg.model_dump(exclude_none=True)`), which `Agent.run()` preserves in `self.messages` history when constructing assistant messages.
* **Trade-off & Rationale:** Certain endpoints (such as Gemini's OpenAI layer) require vendor-specific metadata fields like `thought_signature` in multi-turn history. Stripping messages to pure standard OpenAI schema dicts causes HTTP 400 errors on subsequent turns.

---

## 8. Harness-Driven Independent Verification Loop
* **Choice:** When the LLM returns a response with *no tool calls*, the harness intercepts control and automatically executes `Evaluator.verify()`. If verification fails, stdout and stderr are fed back as a synthetic `user` prompt.
* **Trade-off & Rationale:** Eliminates reliance on the LLM remembering to trigger tests before declaring completion, enforcing an objective verification gate before a task is considered finished.

---

## 9. Empty Response Recovery Nudge
* **Choice:** If an LLM response contains no text and no tool calls, the harness injects a continuation message asking the model to resume work rather than failing or running verification.
* **Trade-off & Rationale:** Gracefully handles unexpected empty completions without wasting iteration limits or triggering false verification attempts.

---

## 10. Workspace Sandboxing Across Tools
* **Choice:** All tools (`read_file`, `edit_file`, `search_files`, `run_command`, `git_diff`) resolve paths relative to `target_dir` and operate strictly within the task directory boundaries.
* **Trade-off & Rationale:** Ensures safety and isolation, preventing agent operations from inadvertently inspecting or modifying files outside the target workspace.
