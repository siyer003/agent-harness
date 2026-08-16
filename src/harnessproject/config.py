"""Configuration for the harness — model, API, iteration limits, paths.

The harness is provider-neutral: it communicates with any OpenAI-compatible
API at the configured `base_url`. Provider resolution priority (highest first):

1. OPENAI_BASE_URL  — explicit OpenAI-compatible endpoint (OpenRouter, Groq,
                       Gemini, RunPod, local vLLM, Ollama, etc.)
2. OPENROUTER_BASE_URL — OpenRouter explicit base URL
3. OPENROUTER_API_KEY alone — auto-configures OpenRouter base URL
4. Default           — Ollama at http://localhost:11434/v1 (last resort)

API key resolution (tried in order, first non-empty wins):
  OPENAI_API_KEY → OPENROUTER_API_KEY → "" (empty; Ollama uses a dummy placeholder)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


# Default model — OpenRouter/hosted provider model ID.
# Override via --model or HARNESS_MODEL env var (e.g. "qwen2.5-coder:7b" for Ollama).
DEFAULT_MODEL = "qwen/qwen-2.5-coder-7b-instruct"

# Default to Ollama running locally.
OLLAMA_BASE_URL = "http://localhost:11434/v1"


@dataclass
class Config:
    """Runtime configuration, filled from env vars, CLI flags, or defaults."""

    model: str = DEFAULT_MODEL
    base_url: str = ""
    api_key: str = ""
    max_iterations: int = 15
    target_dir: str = "."
    trace_path: str = ""
    command_timeout: int = 60
    verbose: bool = False

    @classmethod
    def from_env(cls, **overrides) -> Config:
        """Build a config from environment variables, with kwargs overriding.

        Provider resolution chain (highest priority first):
          1. OPENAI_BASE_URL       — any explicit OpenAI-compatible endpoint
          2. OPENROUTER_BASE_URL   — OpenRouter explicit base URL
          3. OPENROUTER_API_KEY    — auto-configures OpenRouter (no base URL needed)
          4. Default               — Ollama at http://localhost:11434/v1 (last resort)

        API key resolution (first non-empty wins, applied after URL resolution):
          OPENAI_API_KEY → OPENROUTER_API_KEY
        """
        openai_base = os.environ.get("OPENAI_BASE_URL", "")
        openrouter_base = os.environ.get("OPENROUTER_BASE_URL", "")
        openrouter_key = os.environ.get("OPENROUTER_API_KEY", "")

        if openai_base:
            base_url = openai_base
        elif openrouter_base:
            base_url = openrouter_base
        elif openrouter_key:
            # OPENROUTER_API_KEY alone is sufficient to target OpenRouter.
            base_url = "https://openrouter.ai/api/v1"
        else:
            base_url = OLLAMA_BASE_URL

        # Consolidated key fallback: OPENAI_API_KEY → OPENROUTER_API_KEY.
        # Applied regardless of which URL branch was taken so that, e.g., a
        # user who points OPENAI_BASE_URL at OpenRouter can still rely on
        # OPENROUTER_API_KEY without also setting OPENAI_API_KEY.
        api_key = (
            os.environ.get("OPENAI_API_KEY", "")
            or openrouter_key
        )

        if not api_key and base_url == OLLAMA_BASE_URL:
            # Ollama ignores the key entirely, but the openai SDK's client
            # constructor rejects an empty string — "ollama" is a dummy value
            # used solely to satisfy that requirement and is never sent.
            api_key = "ollama"

        model = os.environ.get("HARNESS_MODEL", cls.model)

        defaults = dict(
            model=model,
            base_url=base_url,
            api_key=api_key,
            max_iterations=int(os.environ.get("HARNESS_MAX_ITERATIONS", cls.max_iterations)),
            target_dir=os.environ.get("HARNESS_TARGET_DIR", cls.target_dir),
            command_timeout=int(os.environ.get("HARNESS_COMMAND_TIMEOUT", cls.command_timeout)),
            verbose=os.environ.get("HARNESS_VERBOSE", "").lower() in ("1", "true", "yes"),
        )
        defaults.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**defaults)

    def trace_file_path(self, task_name: str) -> Path:
        """Resolve the trace file path for a given task name."""
        if self.trace_path:
            return Path(self.trace_path)

        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in task_name)
        ts = datetime.now().strftime("%Y%m%dT%H%M%S")
        return Path("traces") / f"{safe_name}-{ts}.jsonl"
