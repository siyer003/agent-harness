"""Coding task harness — run an LLM agent against a codebase, verify deterministically."""

from .config import Config
from .task import TaskSpec
from .trace import TraceLogger

__all__ = ["Config", "TaskSpec", "TraceLogger"]


def main() -> None:
    """Entry point referenced in pyproject.toml."""
    import sys

    from .__main__ import main as _main

    sys.exit(_main())
