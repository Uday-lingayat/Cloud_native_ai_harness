"""Prepare a committed demo, run its repair, and judge the candidate in a fresh sandbox."""

import io
import json
import re
import subprocess
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import docker

from app.agent.loop import EmitEvent, RepairTask, run_agent
from app.config import LLMSettings, fixture_archive_dir
from app.llm.base import LLM, Reply, ToolCall
from app.llm.factory import get_llm
from app.sandbox.docker_sandbox import DockerSandbox

ROOT = Path(__file__).resolve().parents[3]
SOURCES = {
    "demo_repos/inventory_stream": "consumer.py",
    "demo_repos/buggy_calc": "calculator.py",
    "demo_repos/date_ranges": "date_ranges.py",
}


class RepairFailure(RuntimeError):
    """A diagnostic suitable for the task's error field."""


@contextmanager
def workspace(engine: docker.DockerClient, repo: Path) -> Iterator[DockerSandbox]:
    box = DockerSandbox(engine)
    try:
        box.start()
        box.copy_in(repo)
        yield box
    finally:
        box.destroy()


def mock_script(repo: Path, task: RepairTask) -> Iterable[Reply]:
    source = (repo / task.source_file).read_text(encoding="utf-8")
    # Play back the committed reference fix without exposing it inside the sandbox.
    with TemporaryDirectory() as directory:
        work = Path(directory)
        (work / task.source_file).write_bytes(source.encode())
        patch = repo.parents[1] / "scripts" / "reference_fixes" / f"{repo.name}.patch"
        subprocess.run(
            ["git", "apply", "--no-index", "--unidiff-zero", str(patch)],
            cwd=work,
            check=True,
        )
        fixed = (work / task.source_file).read_text(encoding="utf-8")
    for index, (tool, args) in enumerate(
        [
            ("read_file", {"path": task.source_file}),
            (
                "write_file",
                {
                    "path": task.source_file,
                    "content": fixed,
                },
            ),
            ("run_command", {"cmd": task.test_command}),
        ]
    ):
        yield Reply(tool_calls=(ToolCall(str(index), tool, args),))


def check_outcomes(
    name: str, code: int, output: str, count: int, failures: set[str]
) -> set[str]:
    outcomes = re.findall(r"^(PASSED|FAILED) (tests/\S+::\S+)", output, re.MULTILINE)
    failed = {node for status, node in outcomes if status == "FAILED"}
    nodes = {node for _, node in outcomes}
    if code != int(bool(failures)) or failed != failures or len(nodes) != count:
        raise RepairFailure(f"{name}: unexpected pytest results\n{output}")
    return nodes


@contextmanager
def snapshot(repo_url: str) -> Iterator[Path]:
    if repo_url not in SOURCES:
        raise RepairFailure(
            "Unsupported repository. Choose a committed demo repository."
        )
    name = Path(repo_url).name
    # Compose ships the same git archives used locally, without repository history.
    packaged = fixture_archive_dir()
    if packaged is not None:
        with (
            TemporaryDirectory() as directory,
            ZipFile(packaged / f"{name}.zip") as files,
        ):
            files.extractall(directory)
            yield Path(directory) / repo_url
        return
    archive = subprocess.check_output(
        [
            "git",
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=zip",
            "HEAD",
            repo_url,
            f"scripts/reference_fixes/{name}.patch",
        ],
        cwd=ROOT,
    )
    with TemporaryDirectory() as directory:
        with ZipFile(io.BytesIO(archive)) as files:
            files.extractall(directory)
        yield Path(directory) / repo_url


def task_llm(repo: Path, task: RepairTask, settings: LLMSettings) -> LLM:
    return get_llm(
        settings=replace(settings, max_retries=0), script=mock_script(repo, task)
    )


def repair(
    engine: docker.DockerClient,
    repo: Path,
    task: RepairTask,
    settings: LLMSettings,
    emit_event: EmitEvent,
    on_ready: Callable[[], None] | None = None,
) -> str:
    manifest = json.loads((repo / "manifest.json").read_text(encoding="utf-8"))
    if task.test_command != manifest["test_command"]:
        raise RepairFailure("Test command must match the demo manifest")
    pytest = task.test_command + " -rA --color=no"
    emit_event(
        task.id,
        "started",
        {
            "provider": settings.provider,
            "model": settings.model if settings.provider != "mock" else "scripted",
        },
    )
    with workspace(engine, repo) as box:
        baseline = box.exec(pytest, 30)
        nodes = check_outcomes(
            "baseline",
            baseline.exit_code,
            baseline.output,
            manifest["test_count"],
            set(manifest["expected_failing_tests"]),
        )
        failures = len(manifest["expected_failing_tests"])
        emit_event(
            task.id,
            "test_summary",
            {"stage": "baseline", "passed": len(nodes) - failures, "failed": failures},
        )
        if on_ready is not None:
            on_ready()
        with closing(task_llm(repo, task, settings)) as llm:
            run = run_agent(task, box, llm, emit_event)
        if run.reason not in {"model_finished", "tests_passed"}:
            raise RepairFailure(f"Agent stopped: {run.reason}")
        candidate = box.read_file(task.source_file)

    with workspace(engine, repo) as judge:
        baseline_git = judge.exec(f"git init -q && git add -- {task.source_file}", 10)
        if baseline_git.exit_code:
            raise RuntimeError(baseline_git.output)
        judge.write_file(task.source_file, candidate)
        patch = judge.exec(f"git diff --no-ext-diff -- {task.source_file}", 10)
        if patch.exit_code or patch.truncated:
            raise RepairFailure("Could not capture the complete source patch")
        if patch.output:
            emit_event(
                task.id,
                "file_changed",
                {"path": task.source_file, "patch": patch.output},
            )
        final = judge.exec(pytest, 30)
        emit_event(
            task.id,
            "terminal_output",
            {
                "stage": "verification",
                "exit_code": final.exit_code,
                "output": final.output,
            },
        )
        passed = check_outcomes(
            "independent check",
            final.exit_code,
            final.output,
            manifest["test_count"],
            set(),
        )
        if passed != nodes or not patch.output.strip():
            raise RepairFailure(
                "Verification requires the original tests and a nonempty patch"
            )
        emit_event(
            task.id,
            "test_summary",
            {"stage": "independent check", "passed": len(passed), "failed": 0},
        )
    return patch.output
