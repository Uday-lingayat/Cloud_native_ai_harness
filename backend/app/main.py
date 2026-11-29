import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.tasks import router
from app.config import dashboard_dir
from app.db import create_db_engine, init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db = await asyncio.to_thread(create_db_engine)
    try:
        await asyncio.to_thread(init_db, db)
        async with asyncio.TaskGroup() as runners:
            app.state.db = db
            app.state.runners = runners
            yield
    finally:
        await asyncio.to_thread(db.dispose)


app = FastAPI(title="CodeHarness", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if (assets := dashboard_dir()) is not None:
    # The dashboard uses the same /api paths as the Vite development proxy.
    app.include_router(router, prefix="/api", include_in_schema=False)
    app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
