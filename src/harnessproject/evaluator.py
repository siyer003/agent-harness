"""Evaluator — runs the verification command independently and reports pass/fail."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class VerificationResult:
    """Outcome of running a verification command."""

    passed: bool
    exit_code: int
    stdout: str
    stderr: str
    command: str


class Evaluator:
    """Runs a verification command and decides if the task succeeded."""

    def __init__(self, target_dir: str | Path, timeout: int = 60):
        self.target_dir = Path(target_dir)
        self.timeout = timeout

    def verify(self, command: str) -> VerificationResult:
        """Run the verification command and return the result.

        If the command is empty, we treat it as a no-op pass.
        """
        if not command.strip():
            return VerificationResult(
                passed=True,
                exit_code=0,
                stdout="",
                stderr="",
                command=command,
            )

        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self.target_dir),
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired:
            return VerificationResult(
                passed=False,
                exit_code=-1,
                stdout="",
                stderr=f"Verification timed out after {self.timeout}s",
                command=command,
            )
        except Exception as e:
            return VerificationResult(
                passed=False,
                exit_code=-1,
                stdout="",
                stderr=f"Failed to execute verification: {e}",
                command=command,
            )

        stdout = proc.stdout
        stderr = proc.stderr
        exit_code = proc.returncode

        passed = exit_code == 0
        if passed:
            combined_output = (stdout + "\n" + stderr).lower()
            if "no tests ran" in combined_output or "collected 0 items" in combined_output:
                passed = False
                stderr = (stderr + "\n" if stderr else "") + "Verification failed: No tests were run."

        return VerificationResult(
            passed=passed,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            command=command,
        )
