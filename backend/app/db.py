"""Run python -m app.db to initialize the configured database."""

import sqlite3

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.pool import ConnectionPoolEntry

from app.config import database_url
from app.models import Base


def _enable_foreign_keys(
    connection: sqlite3.Connection, record: ConnectionPoolEntry
) -> None:
    connection.execute("PRAGMA foreign_keys=ON").close()


def create_db_engine(url: str | None = None) -> Engine:
    engine = create_engine(database_url() if url is None else url)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_foreign_keys)
    return engine


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)


if __name__ == "__main__":
    engine = create_db_engine()
    try:
        init_db(engine)
        print("Task and event tables are ready.")
    finally:
        engine.dispose()
