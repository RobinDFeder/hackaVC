from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hackavc.api import create_app
from hackavc.settings import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Point the app at a throwaway SQLite file.

    The API suite exercises the same code paths as Postgres without requiring
    a live database, so CI needs no services.
    """
    return Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        db_connect_attempts=1,
        db_connect_delay_seconds=0.0,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
