import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Movement:
    offset: int
    sku: str
    delta: int


def initialize(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE stock (
                warehouse TEXT NOT NULL, sku TEXT NOT NULL, units INTEGER NOT NULL,
                PRIMARY KEY (warehouse, sku)
            );
            CREATE TABLE checkpoints (
                warehouse TEXT PRIMARY KEY, last_offset INTEGER NOT NULL
            );
        """)
