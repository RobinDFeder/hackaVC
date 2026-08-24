from __future__ import annotations

import pytest

from hackavc.core import greet


def test_greet_default() -> None:
    assert greet() == "Hello, world!"


@pytest.mark.parametrize("name", ["hackavc", "Ada", "  spaced  "])
def test_greet_includes_name(name: str) -> None:
    assert name in greet(name)


@pytest.mark.parametrize("name", ["", "   "])
def test_greet_rejects_blank(name: str) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        greet(name)
