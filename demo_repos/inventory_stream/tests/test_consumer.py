import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
from consumer import OffsetGap, apply_batch
from storage import Movement, initialize


@pytest.fixture
def store(tmp_path: Path) -> Path:
    path = tmp_path / "inventory.db"
    initialize(path)
    return path


def snapshot(path: Path, warehouse: str = "east") -> tuple[int, dict[str, int]]:
    with closing(sqlite3.connect(path)) as db:
        checkpoint = db.execute(
            "SELECT last_offset FROM checkpoints WHERE warehouse = ?", (warehouse,)
        ).fetchone()
        stock = db.execute(
            "SELECT sku, units FROM stock WHERE warehouse = ?", (warehouse,)
        )
        return (checkpoint[0] if checkpoint else 0, dict(stock))


def test_signed_movements(store: Path) -> None:
    rows = [
        Movement(1, "sensor", 10),
        Movement(2, "relay", 3),
        Movement(3, "sensor", -4),
    ]
    assert apply_batch(store, "east", rows) == 3
    assert snapshot(store) == (3, {"sensor": 6, "relay": 3})


def test_empty_delivery(store: Path) -> None:
    assert apply_batch(store, "east", []) == 0
    assert snapshot(store) == (0, {})


def test_partition_checkpoints(store: Path) -> None:
    for warehouse, delta in [("east", 8), ("west", 3)]:
        assert apply_batch(store, warehouse, [Movement(1, "relay", delta)]) == 1
        assert snapshot(store, warehouse) == (1, {"relay": delta})


def test_acknowledgement_lost(store: Path) -> None:
    rows = [Movement(1, "sensor", 12), Movement(2, "sensor", -4)]
    apply_batch(store, "east", rows)
    assert apply_batch(store, "east", rows) == 0
    assert snapshot(store) == (2, {"sensor": 8})


def test_overlapping_deliveries(store: Path) -> None:
    rows = [Movement(n, "relay", n) for n in range(1, 5)]
    apply_batch(store, "east", rows[:3])
    assert apply_batch(store, "east", rows[1:]) == 1
    assert snapshot(store) == (4, {"relay": 10})


def test_missing_offset(store: Path) -> None:
    apply_batch(store, "east", [Movement(1, "relay", 5)])
    with pytest.raises(OffsetGap):
        apply_batch(store, "east", [Movement(2, "relay", 7), Movement(4, "sensor", 2)])
    assert snapshot(store) == (1, {"relay": 5})


def test_interrupted_delivery(store: Path) -> None:
    def interrupted() -> Iterator[Movement]:
        yield Movement(1, "relay", 8)
        raise OSError("delivery interrupted")

    with pytest.raises(OSError):
        apply_batch(store, "east", interrupted())
    assert snapshot(store) == (0, {})
    assert apply_batch(store, "east", [Movement(1, "relay", 8)]) == 1


def test_competing_consumers(store: Path) -> None:
    ready = Barrier(2)

    def receive() -> int:
        ready.wait(timeout=5)
        return apply_batch(store, "east", [Movement(1, "sensor", 11)])

    with ThreadPoolExecutor(max_workers=2) as pool:
        workers = [pool.submit(receive) for _ in range(2)]
        assert sorted(worker.result() for worker in workers) == [0, 1]
    assert snapshot(store) == (1, {"sensor": 11})
