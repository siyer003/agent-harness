"""Simple math utility functions for the demo."""

from __future__ import annotations


def add(a: float, b: float) -> float:
    """Return a + b."""
    return a + b


def subtract(a: float, b: float) -> float:
    """Return a - b."""
    return a - b


def multiply(a: float, b: float) -> float:
    """Return a * b."""
    # BUG: This accidentally subtracts instead of multiplying
    return a * b


def divide(a: float, b: float) -> float:
    """Return a / b. Raises ValueError if b is zero."""
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b
