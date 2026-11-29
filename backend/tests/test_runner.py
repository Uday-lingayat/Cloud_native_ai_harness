import asyncio
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import docker
import pytest
from app.db import create_db_engine, init_db
from app.events import list_events
from app.llm.base import Reply
from app.llm.mock import MockLLM
from app.models import Task
from app.runner.state_machine import InvalidTransition
from app.runner.tasks import run_task
from app.sandbox.docker_sandbox import DockerSandbox
from docker.errors import NotFound
from sqlalchemy import Engine
from sqlalchemy.orm import Session


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'runner.db').as_posix()}")
    try:
        init_db(engine)
        yield engine
    finally:
        engine.dispose()


def enqueue(db: Engine, repo_url: str) -> str:
    with Session(db) as session, session.begin():
        task = Task(
            repo_url=repo_url,
            prompt="Repair the failing test",
            test_command="python -m pytest -q tests",
        )
        session.add(task)
        session.flush()
        return task.id


@pytest.mark.docker
@pytest.mark.parametrize(
    ("scenario", "fixture"),
    [
        ("repair", "buggy_calc"),
        ("repair", "date_ranges"),
        ("repair", "inventory_stream"),
        ("agent_error", "buggy_calc"),
        ("false_success", "buggy_calc"),
    ],
)
def test_runner_lifecycle(
    db: Engine,
    engine: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    fixture: str,
) -> None:
    task_id = enqueue(db, f"demo_repos/{fixture}")
    started = []
    original_start = DockerSandbox.start

    def track(box: DockerSandbox) -> None:
        original_start(box)
        assert box.container is not None
        started.append(box.container.id)

    monkeypatch.setattr(DockerSandbox, "start", track)
    if scenario != "repair":
        llm = MockLLM([Reply(text="The tests pass.", input_tokens=4, output_tokens=2)])
        if scenario == "agent_error":
            monkeypatch.setattr(
                llm, "complete", Mock(side_effect=RuntimeError("private details"))
            )
        monkeypatch.setattr("app.runner.repair.task_llm", Mock(return_value=llm))

    asyncio.run(run_task(task_id, db))
    with Session(db) as session:
        task = session.get_one(Task, task_id)
        history = list_events(session, task_id)
        final = "succeeded" if scenario == "repair" else "failed"
        assert task.status == final and task.started_at <= task.finished_at
        assert [e.data["status"] for e in history if e.type == "status_change"] == [
            "starting",
            "running",
            final,
        ]
        assert history[-1].type == "done" and history[-1].data["status"] == final
        assert [e.seq for e in history] == list(range(1, len(history) + 1))
        if scenario == "repair":
            assert task.error is None and task.steps == 3
            expected_change = {
                "buggy_calc": "+    return left / right",
                "date_ranges": "+    days = (end - start).days",
                "inventory_stream": "+            if movement.offset <= checkpoint:",
            }[fixture]
            assert expected_change in task.patch
            assert any(
                e.data.get("stage") == "verification" and e.data["exit_code"] == 0
                for e in history
            )
        elif scenario == "agent_error":
            assert task.error == "Task execution failed (RuntimeError)"
        else:
            assert "independent check" in task.error
            assert (task.input_tokens, task.output_tokens, task.steps) == (4, 2, 1)
    with pytest.raises(InvalidTransition):
        asyncio.run(run_task(task_id, db))
    assert len(started) == (1 if scenario == "agent_error" else 2)
    for ident in started:
        with pytest.raises(NotFound):
            engine.containers.get(ident)


def test_repo_setup_failure(db: Engine) -> None:
    task_id = enqueue(db, "unknown")
    asyncio.run(run_task(task_id, db))
    with Session(db) as session:
        task = session.get_one(Task, task_id)
        assert task.status == "failed" and "Unsupported repository" in task.error
        assert [
            e.data["status"]
            for e in list_events(session, task_id)
            if e.type == "status_change"
        ] == ["starting", "failed"]
