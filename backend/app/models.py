from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: uuid4().hex)
    repo_url: Mapped[str]
    prompt: Mapped[str] = mapped_column(Text)
    test_command: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="queued")
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp()
    )
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    patch: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(server_default="0")
    output_tokens: Mapped[int] = mapped_column(server_default="0")
    steps: Mapped[int] = mapped_column(server_default="0")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_task_seq", "task_id", "seq", unique=True),
        CheckConstraint("seq >= 1", name="ck_events_positive_seq"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"))
    seq: Mapped[int]
    type: Mapped[str]
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.current_timestamp()
    )
