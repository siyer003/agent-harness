"""Task specification — a YAML file describing what the agent should do and how to verify success."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class TaskSpec:
    """Parsed task spec loaded from YAML."""

    name: str
    description: str
    target_dir: str = "."
    verification_command: str = ""
    max_iterations: int | None = None
    files: list[str] = field(default_factory=list)
    directories: list[str] = field(default_factory=list)

    @classmethod
    def from_file(cls, path: str | Path) -> TaskSpec:
        """Load a TaskSpec from a YAML file."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Task spec not found: {path}")

        with open(path) as f:
            data = yaml.safe_load(f)

        if not isinstance(data, dict):
            raise ValueError(f"Task spec must be a YAML mapping, got {type(data).__name__}")

        required = ["name", "description"]
        missing = [k for k in required if k not in data]
        if missing:
            raise ValueError(f"Task spec missing required keys: {missing}")

        return cls(
            name=data["name"],
            description=data["description"],
            target_dir=data.get("target_dir", "."),
            verification_command=data.get("verification_command", ""),
            max_iterations=data.get("max_iterations"),
            files=data.get("files", []),
            directories=data.get("directories", []),
        )

    def resolved_target_dir(self, cli_target: str | None = None) -> str:
        """Return the effective target directory, preferring CLI override."""
        if cli_target:
            return cli_target
        if self.target_dir and self.target_dir != ".":
            return self.target_dir
        return "."
