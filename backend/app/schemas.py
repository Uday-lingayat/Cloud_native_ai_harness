from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.runner.repair import SOURCES


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    repo_url: str
    prompt: str = Field(min_length=1)
    test_command: Literal["python -m pytest -q tests"] = "python -m pytest -q tests"

    @field_validator("repo_url")
    @classmethod
    def supported_repo(cls, value: str) -> str:
        if value not in SOURCES:
            raise ValueError(
                f"Choose a committed demo repository: {', '.join(SOURCES)}"
            )
        return value


class TaskAccepted(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str


class TaskSummary(TaskAccepted):
    repo_url: str
    prompt: str
    created_at: datetime


class TaskDetail(TaskSummary):
    test_command: str
    started_at: datetime | None
    finished_at: datetime | None
    patch: str | None
    error: str | None
    input_tokens: int
    output_tokens: int
    steps: int


class EventDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    task_id: str
    seq: int
    type: str
    data: dict[str, Any]
    created_at: datetime
