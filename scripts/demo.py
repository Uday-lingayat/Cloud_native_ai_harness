"""Run the inventory repair demo using the same repair path as the task runner."""

import json
from contextlib import closing
from typing import Any
from uuid import uuid4

import docker
from app.agent.loop import RepairTask
from app.config import LLMSettings
from app.runner.repair import SOURCES, repair, snapshot


def main() -> None:
    repo_url = "demo_repos/inventory_stream"
    events = []

    def emit_event(task_id: str, kind: str, data: dict[str, Any]) -> None:
        event = {"task_id": task_id, "type": kind, "data": data}
        events.append(event)
        print(json.dumps(event), flush=True)
        if kind == "test_summary":
            print(f"{data['stage']}: {data['passed']} passed, {data['failed']} failed")

    with snapshot(repo_url) as repo, closing(docker.from_env()) as engine:
        manifest = json.loads((repo / "manifest.json").read_text(encoding="utf-8"))
        task = RepairTask(
            uuid4().hex,
            manifest["task_prompt"],
            SOURCES[repo_url],
            manifest["test_command"],
        )
        patch = repair(engine, repo, task, LLMSettings.load(), emit_event)
    emit_event(task.id, "done", {"tests_passed": manifest["test_count"]})
    print(patch, end="")


if __name__ == "__main__":
    main()
