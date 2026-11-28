import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.events import emit_event, list_events
from app.models import Task
from app.runner.tasks import run_task
from app.schemas import EventDetail, TaskAccepted, TaskCreate, TaskDetail, TaskSummary

router = APIRouter(prefix="/tasks")


def _enqueue(db: Engine, body: TaskCreate) -> TaskAccepted:
    with Session(db) as session, session.begin():
        row = Task(**body.model_dump())
        session.add(row)
        session.flush()
        emit_event(row.id, "status_change", {"status": row.status}, session=session)
        return TaskAccepted.model_validate(row)


async def _dispatch(task_id: str, db: Engine) -> None:
    try:
        await run_task(task_id, db)
    except Exception as exc:  # noqa: BLE001 - keep dispatch errors isolated from other tasks.
        logging.getLogger(__name__).error(
            "task_id=%s dispatch error=%s", task_id, type(exc).__name__
        )


@router.post("", status_code=202)
async def create_task(body: TaskCreate, request: Request) -> TaskAccepted:
    db = request.app.state.db
    queued = await asyncio.to_thread(_enqueue, db, body)
    request.app.state.runners.create_task(_dispatch(queued.id, db))
    return queued


@router.get("")
def get_tasks(request: Request) -> list[TaskSummary]:
    with Session(request.app.state.db) as session:
        rows = session.scalars(select(Task).order_by(Task.created_at.desc(), Task.id))
        return [TaskSummary.model_validate(row) for row in rows]


def _task(session: Session, task_id: str) -> Task:
    row = session.get(Task, task_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return row


@router.get("/{task_id}")
def get_task(task_id: str, request: Request) -> TaskDetail:
    with Session(request.app.state.db) as session:
        return TaskDetail.model_validate(_task(session, task_id))


@router.get("/{task_id}/events")
def get_events(
    task_id: str, request: Request, after_seq: Annotated[int, Query(ge=0)] = 0
) -> list[EventDetail]:
    with Session(request.app.state.db) as session:
        _task(session, task_id)
        return [
            EventDetail.model_validate(row)
            for row in list_events(session, task_id, after_seq=after_seq)
        ]


def _stream_batch(
    db: Engine, task_id: str, cursor: int
) -> tuple[list[EventDetail], bool]:
    with Session(db) as session:
        # Read completion first so a concurrent final commit cannot hide its events.
        finished = session.scalar(
            select(Task.finished_at.is_not(None)).where(Task.id == task_id)
        )
        if finished is None:
            raise HTTPException(status_code=404, detail="Task not found")
        events = list_events(session, task_id, after_seq=cursor, limit=100)
        return [EventDetail.model_validate(row) for row in events], finished


@router.get("/{task_id}/stream", response_class=StreamingResponse)
def stream_events(
    task_id: str,
    request: Request,
    after_seq: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
    last_event_id: Annotated[int, Header(ge=0, le=2**63 - 1)] = 0,
) -> Response:
    db = request.app.state.db
    cursor = max(after_seq, last_event_id)
    first = _stream_batch(db, task_id, cursor)
    if not first[0] and first[1]:
        # Tell EventSource to stop reconnecting once it has the complete history.
        return Response(status_code=204)

    async def frames() -> AsyncIterator[str]:
        after = cursor
        batch, finished = first
        while True:
            for event in batch:
                yield f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"
                after = event.seq
            if len(batch) < 100:
                if finished:
                    return
                await asyncio.sleep(0.25)
            if await request.is_disconnected():
                return
            batch, finished = await asyncio.to_thread(_stream_batch, db, task_id, after)

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
