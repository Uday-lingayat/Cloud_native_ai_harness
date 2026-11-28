from typing import Any

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.models import Event


def emit_event(
    task_id: str, kind: str, data: dict[str, Any], *, session: Session
) -> None:
    """Append an event in the caller's transaction."""
    next_seq = (
        select(func.coalesce(func.max(Event.seq), 0) + 1)
        .where(Event.task_id == task_id)
        .scalar_subquery()
    )
    # SQLite serializes writers. Allocate the sequence inside the INSERT so
    # concurrent sessions cannot both read the same maximum before writing.
    session.execute(
        insert(Event).values(task_id=task_id, seq=next_seq, type=kind, data=data)
    )


def list_events(
    session: Session, task_id: str, *, after_seq: int = 0, limit: int | None = None
) -> list[Event]:
    query = (
        select(Event)
        .where(Event.task_id == task_id, Event.seq > after_seq)
        .order_by(Event.seq)
        .limit(limit)
    )
    return list(session.scalars(query))
