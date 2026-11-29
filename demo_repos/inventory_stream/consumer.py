import sqlite3
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path

from storage import Movement


class OffsetGap(ValueError):
    pass


def apply_batch(path: Path, warehouse: str, movements: Iterable[Movement]) -> int:
    """Apply an ordered delivery and return the number of new movements."""
    applied = 0
    with closing(sqlite3.connect(path)) as db:
        for movement in movements:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT last_offset FROM checkpoints WHERE warehouse = ?",
                    (warehouse,),
                ).fetchone()
                checkpoint = row[0] if row else 0
                if movement.offset == checkpoint:
                    continue
                db.execute(
                    """INSERT INTO stock VALUES (?, ?, ?)
                       ON CONFLICT(warehouse, sku) DO UPDATE SET units = units + excluded.units""",
                    (warehouse, movement.sku, movement.delta),
                )
                db.execute(
                    """INSERT INTO checkpoints VALUES (?, ?)
                       ON CONFLICT(warehouse) DO UPDATE SET last_offset = excluded.last_offset""",
                    (warehouse, movement.offset),
                )
                applied += 1
    return applied
