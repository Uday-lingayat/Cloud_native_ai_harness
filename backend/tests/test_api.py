from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from app.main import app
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "DATABASE_URL", f"sqlite:///{(tmp_path / 'api.sqlite3').as_posix()}"
    )
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    runner = AsyncMock()
    monkeypatch.setattr("app.api.tasks.run_task", runner)
    with TestClient(app) as client:
        yield client


def test_task_api(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/tasks").json() == []
    body = {"repo_url": "demo_repos/buggy_calc", "prompt": "Fix calculator division"}
    created = client.post("/tasks", json=body)
    assert created.status_code == 202
    task_id = created.json()["id"]
    assert created.json() == {"id": task_id, "status": "queued"}
    path = f"/tasks/{task_id}"
    detail = client.get(path).json()
    assert detail["prompt"] == body["prompt"] and detail["patch"] is None
    assert detail["test_command"] == "python -m pytest -q tests"
    assert [row["id"] for row in client.get("/tasks").json()] == [task_id]
    events = client.get(f"{path}/events").json()
    assert [
        (row["task_id"], row["seq"], row["type"], row["data"]) for row in events
    ] == [(task_id, 1, "status_change", {"status": "queued"})]
    assert client.get(f"{path}/events?after_seq=1").json() == []
    assert client.get(f"{path}/events?after_seq=-1").status_code == 422


def test_reject_invalid_requests(client: TestClient) -> None:
    body = {"repo_url": "demo_repos/date_ranges", "prompt": "Fix date range"}
    for changes in (
        {"prompt": "  "},
        {"repo_url": "unknown"},
        {"test_command": "other"},
    ):
        assert client.post("/tasks", json=body | changes).status_code == 422
    assert client.get("/tasks").json() == []
    assert client.get("/tasks/missing").status_code == 404
    assert client.get("/tasks/missing/events").status_code == 404
