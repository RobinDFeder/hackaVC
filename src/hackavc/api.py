"""FastAPI application wired to Postgres."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hackavc import __version__
from hackavc.db import Database
from hackavc.models import Item
from hackavc.schemas import Health, ItemCreate, ItemRead
from hackavc.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def get_db(request: Request) -> Database:
    """Return the Database owned by the running app."""
    db: Database = request.app.state.db
    return db


async def get_session(
    db: Annotated[Database, Depends(get_db)],
) -> AsyncIterator[AsyncSession]:
    async for session in db.session():
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Pass ``settings`` in tests to point at another database."""
    resolved = settings or get_settings()
    logging.basicConfig(level=resolved.log_level.upper())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(resolved.database_url, echo=resolved.sql_echo)
        app.state.db = db
        app.state.settings = resolved
        await db.wait_until_ready(
            resolved.db_connect_attempts,
            resolved.db_connect_delay_seconds,
        )
        await db.create_all()
        logger.info("schema ready")
        try:
            yield
        finally:
            await db.dispose()

    app = FastAPI(
        title="hackavc API",
        version=__version__,
        lifespan=lifespan,
    )

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"service": "hackavc", "version": __version__}

    @app.get("/health", response_model=Health)
    async def health(
        response: Response,
        db: Annotated[Database, Depends(get_db)],
    ) -> Health:
        alive = await db.ping()
        if not alive:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return Health(status="degraded", database="down")
        return Health(status="ok", database="up")

    @app.get("/items", response_model=list[ItemRead])
    async def list_items(session: SessionDep) -> list[Item]:
        result = await session.execute(select(Item).order_by(Item.id))
        return list(result.scalars().all())

    @app.post(
        "/items",
        response_model=ItemRead,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_item(payload: ItemCreate, session: SessionDep) -> Item:
        item = Item(name=payload.name)
        session.add(item)
        await session.commit()
        await session.refresh(item)
        return item

    return app


# Module-level instance for ``uvicorn hackavc.api:app``.
app = create_app()
