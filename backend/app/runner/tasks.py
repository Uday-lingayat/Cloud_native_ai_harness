import asyncio
from contextlib import closing
from typing import Any

import docker
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.agent.loop import RepairTask
from app.config import LLMSettings
from app.events import emit_event
from app.llm.openai_compatible import LLMError
from app.models import Task
from app.runner.repair import SOURCES, RepairFailure, repair, snapshot
from app.runner.state_machine import transition_status


async def run_task(task_id: str, db: Engine) -> None:
    """Run a queued task without blocking the API event loop."""
    await asyncio.to_thread(_run_task, task_id, db)


def _run_task(task_id: str, db: Engine) -> None:
    # Claim before entering error handling: a second runner must not finalize
    # a task owned by the first one.
    with Session(db) as session, session.begin():
        transition_status(session, task_id, "starting")
        row = session.get_one(Task, task_id)
        repo_url, prompt, command = row.repo_url, row.prompt, row.test_command

    def running() -> None:
        with Session(db) as session, session.begin():
            transition_status(session, task_id, "running")

    def record(ident: str, kind: str, data: dict[str, Any]) -> None:
        with Session(db) as session, session.begin():
            emit_event(ident, kind, data, session=session)
            if kind == "model_response":
                row = session.get_one(Task, ident)
                row.steps = data["step"]
                row.input_tokens += data["input_tokens"] or 0
                row.output_tokens += data["output_tokens"] or 0
            elif kind == "file_changed":
                session.get_one(Task, ident).patch = data["patch"]

    error = None
    try:
        with snapshot(repo_url) as repo, closing(docker.from_env()) as engine:
            task = RepairTask(task_id, prompt, SOURCES[repo_url], command)
            repair(engine, repo, task, LLMSettings.load(), record, running)
    except (RepairFailure, LLMError) as exc:
        error = str(exc)
    except Exception as exc:  # noqa: BLE001 - finalize the claimed task on any worker exception.
        # Transport errors may include private connection settings.
        error = f"Task execution failed ({type(exc).__name__})"

    status = "failed" if error is not None else "succeeded"
    with Session(db) as session, session.begin():
        transition_status(session, task_id, status)
        if error is not None:
            session.get_one(Task, task_id).error = error
            emit_event(task_id, "error", {"message": error}, session=session)
        emit_event(task_id, "done", {"status": status}, session=session)
