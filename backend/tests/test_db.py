from collections.abc import Iterator
from pathlib import Path

import pytest
from app.db import create_db_engine, init_db
from app.models import Event, Task
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv(
        "DATABASE_URL", f"sqlite:///{(tmp_path / 'db.sqlite3').as_posix()}"
    )
    db = create_db_engine()
    try:
        init_db(db)
        yield db
    finally:
        db.dispose()


def test_tasks_and_events_survive_reopen(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        task = Task(
            repo_url="demo_repos/buggy_calc",
            prompt="Fix division",
            test_command="pytest",
        )
        session.add(task)
        session.flush()
        task_id = task.id
        session.add(
            Event(
                task_id=task_id, seq=1, type="status_change", data={"status": "queued"}
            )
        )
    engine.dispose()
    reopened = create_db_engine()
    try:
        init_db(reopened)
        with Session(reopened) as session:
            stored = session.get(Task, task_id)
            assert stored is not None
            assert (stored.repo_url, stored.prompt, stored.test_command) == (
                "demo_repos/buggy_calc",
                "Fix division",
                "pytest",
            )
            assert stored.status == "queued" and stored.created_at is not None
            assert (stored.steps, stored.input_tokens, stored.output_tokens) == (
                0,
                0,
                0,
            )
            assert (
                stored.started_at,
                stored.finished_at,
                stored.patch,
                stored.error,
            ) == (None,) * 4
            entry = session.scalars(select(Event).where(Event.task_id == task_id)).one()
            assert entry.id and entry.created_at
            assert (entry.seq, entry.type, entry.data) == (
                1,
                "status_change",
                {"status": "queued"},
            )
    finally:
        reopened.dispose()


def test_event_sequence_is_per_task(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        for task_id in ("first", "second"):
            session.add(
                Task(
                    id=task_id, repo_url="demo", prompt="repair", test_command="pytest"
                )
            )
            session.flush()
            session.add(Event(task_id=task_id, seq=1, type="done", data={}))

    for task_id, seq in (("first", 1), ("first", 0), ("missing", 1)):
        with pytest.raises(IntegrityError), Session(engine) as session, session.begin():
            session.add(Event(task_id=task_id, seq=seq, type="done", data={}))
