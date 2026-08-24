"""Core logic for hackavc.

Keep the real work here so it stays importable and testable, independent of
how it gets invoked (CLI, library, notebook, web handler).
"""

from __future__ import annotations


def greet(name: str = "world") -> str:
    """Return a greeting for ``name``.

    >>> greet("hackavc")
    'Hello, hackavc!'
    """
    if not name.strip():
        raise ValueError("name must not be empty")
    return f"Hello, {name}!"
