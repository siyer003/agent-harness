"""Configuration for the harness — model, API, iteration limits, paths.

The harness is provider-neutral: it communicates with any OpenAI-compatible
API at the configured `base_url`. Provider resolution priority:

1. OPENAI_BASE_URL  — explicit OpenAI-compatible endpoint (covers Ollama,
                       RunPod, local vLLM, etc.)
2. OPENROUTER_BASE_URL — OpenRouter
3. Default           — Ollama at http://localhost:11434/v1

API key priority: OPENAI_API_KEY → OPENROUTER_API_KEY → empty (no key
needed for local Ollama).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


# Default model — Ollama naming convention (provider-neutral default).
DEFAULT_MODEL = "qwen2.5-coder:14b"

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
          OPENAI_BASE_URL → OPENROUTER_BASE_URL → Ollama default
        """
        openai_base = os.environ.get("OPENAI_BASE_URL", "")
        openrouter_base = os.environ.get("OPENROUTER_BASE_URL", "")
        if openai_base:
            base_url, api_key, source = (
                openai_base,
                os.environ.get("OPENAI_API_KEY", ""),
                "OPENAI_BASE_URL",
            )
        elif openrouter_base:
            base_url, api_key, source = (
                openrouter_base,
                os.environ.get("OPENROUTER_API_KEY", ""),
                "OPENROUTER_BASE_URL",
            )
        else:
            # Ollama ignores the key entirely, but the openai SDK's client
            # constructor rejects an empty/None api_key outright — this
            # placeholder exists only to satisfy that check.
            base_url, api_key, source = OLLAMA_BASE_URL, "ollama", "default (Ollama)"
        model = os.environ.get("HARNESS_MODEL", cls.model)

        # Fall back to local Ollama if no provider base URL was specified.
        if not base_url:
            base_url = OLLAMA_BASE_URL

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
