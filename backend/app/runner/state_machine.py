from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.events import emit_event
from app.models import Task

# Keyed by destination so SQLite can check the source state in the same UPDATE.
_ALLOWED_FROM = {
    "starting": ("queued",),
    "running": ("starting",),
    "succeeded": ("running",),
    "failed": ("starting", "running"),
    "cancelled": ("queued", "starting", "running"),
}


class InvalidTransition(ValueError):
    pass


def transition_status(session: Session, task_id: str, new_status: str) -> None:
    """Apply a lifecycle transition in the caller's transaction."""
    sources = _ALLOWED_FROM.get(new_status, ())
    change = (
        update(Task)
        .where(Task.id == task_id, Task.status.in_(sources))
        .values(status=new_status)
    )
    if new_status == "starting":
        change = change.values(started_at=func.current_timestamp())
    elif new_status in {"succeeded", "failed", "cancelled"}:
        change = change.values(finished_at=func.current_timestamp())

    if session.scalar(change.returning(Task.id)) is not None:
        emit_event(task_id, "status_change", {"status": new_status}, session=session)
        return
    current = session.scalar(select(Task.status).where(Task.id == task_id))
    if current is None:
        raise LookupError(f"Task {task_id} does not exist")
    raise InvalidTransition(
        f"Task {task_id}: cannot transition from {current!r} to {new_status!r}"
    )
