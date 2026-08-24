from __future__ import annotations

import pytest

from hackavc.settings import Settings, get_settings


def test_defaults_point_at_local_postgres() -> None:
    assert Settings().database_url.startswith("postgresql+asyncpg://")


def test_database_url_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@db:5432/x")
    assert get_settings().database_url == "postgresql+asyncpg://u:p@db:5432/x"
