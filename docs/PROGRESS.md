# PROGRESS.md: Living status (update at the end of EVERY session)

## Current state

- **Current phase:** Phase 3
- **Last completed milestone:** 3.4 Frontend in Docker Compose
- **Current milestone:** Phase 3 exit recording (pending)
- **Last updated:** 2026-11-29
- **Does `make test` pass?** All 70 passed with Docker running, with zero skips.

## What works right now

To open the task workspace on Windows, start Docker Desktop in Linux container mode. From a regular Git checkout, run `make sandbox-image` once to prepare the offline task image. Start the dashboard and API together:

```powershell
docker compose up --build --wait
```

Open [the Compose dashboard](http://127.0.0.1:8000/), select a demo repository, enter a prompt, and submit. Compose uses MockLLM. The production frontend, task API, and live event stream share the same loopback port. For frontend development, run `npm.cmd --prefix frontend ci` and `npm.cmd --prefix frontend run dev` with the API running on port 8000.

For the Compose demo, use Docker Desktop in Linux container mode and run these commands from the repository root. The build packages demo fixtures from Git HEAD, so run it in a regular Git checkout. Task history lives in the `backend-data` volume.

```powershell
make sandbox-image
docker compose up --build --wait
curl.exe -fsS http://127.0.0.1:8000/health
.\scripts\verify_compose.ps1
docker compose down
```

To submit a demo task, start the API from the repository root in PowerShell with Docker Desktop running and the sandbox image built.

```powershell
$env:LLM_PROVIDER = 'mock'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window, submit the calculator task and repeat the last command until the response shows `succeeded` and includes the patch.

```powershell
$body = @{ repo_url = 'demo_repos/buggy_calc'; prompt = 'Fix calculator division' } | ConvertTo-Json -Compress
$task = $body | curl.exe -fsS -H 'Content-Type: application/json' --data-binary '@-' http://127.0.0.1:8000/tasks | ConvertFrom-Json
curl.exe -fsS "http://127.0.0.1:8000/tasks/$($task.id)"
```

To watch the task after submitting it, run the following in the same PowerShell window:

```powershell
curl.exe -N "http://127.0.0.1:8000/tasks/$($task.id)/stream"
```

The stream replays committed history and follows new events until completion. Each SSE ID is the task event sequence number. To resume, supply the last sequence received in the `Last-Event-ID` header or the `after_seq` query parameter. If both are present, the stream uses the larger value.

From the repository root, run `.\.venv\Scripts\python.exe -m app.db` to create the SQLite task and event tables. The default file is `db.sqlite3`; override it with `DATABASE_URL` in the environment or root `.env`. Running setup again preserves existing rows.

`make setup` installs the backend package, pytest, and Ruff in the project's Python 3.11 virtual environment. The example environment lists all six LLM settings and defaults to `mock`.

The inventory, calculator, and date-range demo repos each have a task README, a machine-readable manifest, and an independently runnable pytest suite. Their reference patches live in `scripts/reference_fixes/`.

`DockerSandbox` runs commands and handles UTF-8 workspace files in a fresh offline container. Copy a repo before running commands or using the file helpers. Each container gets an anonymous writable workspace volume, removed during destruction. The orphan cleanup helper defaults to dry-run and accepts a minimum age and the full IDs of active tasks.

## Next step

Record the Phase 3 exit demo using the inventory stream challenge, from form submission through live trace, baseline failure, passing independent tests, and the final patch.

## Known issues / open questions

- The API tests currently emit one Starlette deprecation warning for the httpx TestClient transport.

## How to run the current demo

Use native Windows PowerShell with GNU Make. On a machine with Chocolatey, install Make once from an elevated PowerShell with `choco install make -y`, then reopen PowerShell and check `make --version`.

From the repository root, run each command on its own line:

```powershell
make setup
docker version
make sandbox-image
make test
make lint
.\.venv\Scripts\python.exe scripts\verify_demo_repos.py
.\.venv\Scripts\python.exe scripts\verify_demo_repos.py --docker
make demo
```

Use the Linux engine in Docker Desktop and confirm `docker version` prints a Server section. Building the image needs package downloads on a cold cache. Expect the backend suite to report `70 passed` and Ruff to report clean lint and formatting. Both verifier modes extract the committed fixtures from Git HEAD. Docker mode runs each baseline and each fixed copy in a fresh offline container. Both print:

```text
buggy_calc: 3 passed, 1 failed
buggy_calc: 4 passed, 0 failed
date_ranges: 4 passed, 1 failed
date_ranges: 5 passed, 0 failed
inventory_stream: 4 passed, 4 failed
inventory_stream: 8 passed, 0 failed
```

`make demo` uses the provider selected in the environment or root `.env`. For a zero-cost run in PowerShell, set `$env:LLM_PROVIDER = 'mock'`, run `make demo`, then remove that override with `Remove-Item Env:LLM_PROVIDER`. The demo checks the inventory consumer's four expected failures, runs the agent, and transfers its candidate consumer into a fresh sandbox with the original tests. It prints the diff only after all eight pass. It permits up to eight model calls, checks a cumulative 20,000-token budget and a 180-second deadline, and disables provider retries.

For the first hosted demo, set `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=openrouter/free`, and `LLM_MAX_RETRIES=0` in the ignored root `.env`. Put an OpenRouter key in `LLM_API_KEY`. The free router selects an available model supporting the requested tools and can select a different model on each call. Later, set `LLM_MODEL` to a specific tool-capable OpenRouter model ID. Check its price and set a spending limit before a paid run. [OpenRouter API keys](https://openrouter.ai/settings/keys) · [Free model routing](https://openrouter.ai/docs/guides/routing/routers/free-router)

`backend/app/agent/tools.py` exposes tool schemas and `execute_tool(call, sandbox)`. The four file and directory tools accept workspace-relative paths. Search matches literal text and returns grep line numbers. The command tool starts in `/workspace` under the container's existing filesystem permissions and 30-second timeout. Results include an exit code, output, and truncation flag. Long output retains the first 2 KiB and last 8 KiB.

### LLM configuration and smoke check

During `make demo`, the initial event identifies the configured route. Each `model_response` event shows the model ID reported for that step and its input/output token counts. An omitted model ID appears as `unreported`.

`app.llm.factory.get_llm()` defaults to a fresh mock. Supply a sequence of `Reply` objects with `script=` for deterministic tool calls. For a compatible service, set `LLM_PROVIDER=openai_compatible`, its base URL, its tool-capable model ID, and its key in the root `.env`. Process environment variables take precedence. For a local Ollama endpoint that ignores authentication, use a non-secret placeholder key. Use `close()` when finished with the client.

The adapter logs task ID, provider, model, and reported input/output tokens at INFO level. Missing usage is recorded as unknown. To estimate cost, apply the provider's current rates for the selected model. Mock replies default to zero tokens. HTTP 429 responses use the configured retry limit with exponential backoff and jitter.

The live smoke check makes one request with retries disabled. After confirming the provider budget alert and authorizing quota use, run from PowerShell:

```powershell
$env:RUN_LIVE_LLM = '1'
try { .\.venv\Scripts\python.exe -m pytest -q -rs backend/smoke/test_llm_provider.py }
finally { Remove-Item Env:RUN_LIVE_LLM }
```

The smoke check skips when the key or explicit opt-in is absent. The default suite exercises the real SDK against intercepted HTTP responses. OpenRouter setup: [OpenAI-compatible quickstart](https://openrouter.ai/docs/quickstart).

## Environment notes

- LLM provider: set via `.env` (`LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`; see `.env.example` and D-14).
  OpenRouter free routing is the initial hosted provider. Most development uses the mock.
- Use free routing for the initial hosted run. Confirm the budget and approval before switching to a paid model.
- Local checks use Python 3.11 in `.venv`. Make invokes its interpreter directly, so activation is optional. On Windows, setup selects `py -3.11`, then tries uv if the launcher is absent, then falls back to `python` on PATH. This machine used its installed uv-managed Python 3.11.12 and GNU Make 4.4.1.
- Docker is required starting with the sandbox integration tests in 1.2. Run benchmarks on a Linux cloud VM.

---

## Session log (newest first, one entry per session)

### 2026-11-29 — Workspace visual update

Updated the task list and detail view to a compact white workspace with a light navigation rail, bordered task cards, and the supplied cream, sage, olive, rust, and deep olive palette. Task history can be searched and filtered by repository or status. Verified search, task navigation, form focus, and the 375-pixel layout in Chrome against the rebuilt Compose app. All 70 backend tests, four frontend tests, the Vite build, and Ruff passed. [Desktop](proof/workspace-design/workspace.png) · [Mobile](proof/workspace-design/mobile.png) · [Task detail](proof/workspace-design/detail.png)

### 2026-11-29 — Inventory recovery challenge and GitHub commit selection

Made the SQLite warehouse inventory consumer the default dashboard and CLI demo. Its committed baseline fails on lost acknowledgements, overlapping deliveries, missing offsets, and interrupted batches. The reference repair applies stock movements and their per-warehouse checkpoint in one transaction. All eight original tests passed after repair on a temporary host copy and in offline containers, including the concurrent-consumer check.

Chrome submitted the default inventory prompt to the Compose dashboard. MockLLM replayed the reference repair, and the independent sandbox confirmed eight passes against the original four-pass, four-failure baseline. [Dashboard screenshot](proof/inventory-stream/succeeded.png) · [Task result and patch](proof/inventory-stream/result.json)

Added milestone 4.2a after repo caching. A pasted public GitHub URL opens a paginated commit picker with branch and tag selection. The chosen commit supplies the immutable SHA automatically. Implementation is scheduled for Phase 4.

### 2026-11-29 — Compose dashboard

The Compose build compiles the dashboard in a Node stage and copies the production assets into the existing FastAPI image. The app serves them on port 8000 alongside the original task API and the dashboard's `/api/tasks` routes. Rebuilt the existing demo project with `docker compose -p codeharness-ui32 up --build --wait` to retain its task history.

Chrome submitted a MockLLM calculator repair through the port 8000 dashboard and received trace events during startup. The page recovered after a simulated connection interruption and showed the final patch and four passing tests. All observed HTTP resource URLs shared the dashboard origin. The PowerShell Compose smoke check, 69 backend tests, four frontend tests, the bundled Vite build, and Ruff passed. [Screenshot](proof/3.4/succeeded.png) · [Task result](proof/3.4/result.json)

### 2026-11-29 — Live task detail

Submitting a task opens its detail page. Select a prompt in the task list to revisit its trace, terminal output, and patch. The detail page loads event history, follows one SSE stream, and batches updates every 100 ms. Each pane follows new output while the reader stays at its bottom.

Verified in Chrome using MockLLM and live Docker. Task `395304c18c314669bd4473ab38ac2866` displayed trace events during startup and finished with the division patch and four independently passing tests. After a simulated network interruption, the displayed trace and terminal sequence IDs matched the API history. Reload restored the completed run. Checked the 375-pixel layout. All four frontend tests, the production build, all 69 backend tests, and Ruff passed. [Screenshot](proof/3.3/succeeded.png) · [Task result](proof/3.3/result.json)

### 2026-11-29 — Browser task workspace

Chrome submitted a calculator task through the React form and displayed queued, starting, running, and succeeded through polling. The Compose backend ran MockLLM and verified all four original tests in a fresh offline sandbox. Captured the [submitted form](proof/3.2/submit.png), [completed task](proof/3.2/succeeded.png), and [matching API result](proof/3.2/result.json). Verified the layout at 375 pixels and the launch instructions when opening the HTML directly. Both frontend tests and the production build passed. The backend suite passed all 69 tests and Ruff passed.

An earlier browser check against a temporary Windows-hosted API timed out while its Git archive process was waiting. The completed check used the documented Compose backend. The verification stack runs under project name `codeharness-ui32` and can be stopped with `docker compose -p codeharness-ui32 down`.

### 2026-11-28 - Task event streaming

Verified live delivery with curl against a local API and an offline Docker calculator task using MockLLM. The first frame arrived while task `0e9bc7bdd7d84f83bc5b96865d3d9c9d` was starting. All 20 frames matched stored history through the final done event. Reconnecting with `Last-Event-ID: 5` and `after_seq=2` returned exactly events 6 through 20. The API regression test also covers multi-batch replay and reconnect after completion.

### 2026-11-28 — Phase 2 exit

Submitted one committed calculator task to the local Uvicorn API with `curl.exe -X POST` and polled its detail endpoint. Task `ee8655ae1c2d44889d7b580a5fd1205c` reached `succeeded`. The baseline had three passes and one failure. The returned patch changed `left // right` to `left / right`, and all four original tests passed in the fresh verification sandbox.

OpenRouter's `openrouter/free` route reported 8,504 input and 556 output tokens across seven responses. Steps 1 and 3 used `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, step 2 used `baidu/ernie-5.5-flash-preview:free`, step 4 used `liquid/lfm-3-1.7b:free`, steps 5 and 6 used `recursive/flint-v1.0:free`, and step 7 used `nvidia/nemotron-3.5-super-vl:free`. Provider retries were disabled.

All 68 backend tests ran and passed. Ruff lint and formatting passed. After the acceptance assertions passed, Windows briefly held the temporary SQLite file open. Removed the database and its empty directory on a separate cleanup attempt.

### 2026-11-28 — Compose backend

Recorded the approved backend socket mount in D-18. Ran `docker compose -p codeharness-m26 up --build --wait` on Docker Desktop and verified the loopback binding. The PowerShell curl check returned a successful calculator patch and four independent test passes with MockLLM. Inspected both task containers during the repeat run. Each had network mode `none` and a single workspace volume. Both were removed after completion. Stopped the verification stack with `docker compose down`. All 68 local tests ran and passed, and Ruff lint and formatting passed.

### 2026-11-28 — Compose isolation review

Traced the API submission path to the runner's Docker client. Requested a choice between backend-only access to the Desktop engine and a dedicated engine before configuring Compose. Milestone 2.6 remains open.

### 2026-11-28 — Task HTTP API

Added FastAPI and Uvicorn with user approval. The API persists submissions before dispatching the runner and supports task listing, detail, incremental event history, and health checks. Verified with curl, MockLLM, a temporary SQLite database, and live Docker. The calculator task returned queued, then succeeded with the division patch. Its 20 events included the baseline (3 passed, 1 failed) and independent check (4 passed). All 68 backend tests passed with zero skips. Ruff lint and formatting passed.

### 2026-11-27 — Task runner

Completed milestone 2.4. Call `await run_task(task_id, db_engine)` from `app.runner.tasks` for a queued row. The repository identifiers supported here are `demo_repos/buggy_calc` and `demo_repos/date_ranges`, with their manifest test commands. Blocking Docker, Git, LLM, and SQLite work runs on a worker thread. Each model response persists usage and progress. The runner stores the patch and uses a fresh container with the original tests to decide success.

Setup failures now follow `starting → failed`. Live Docker tests verified both fixture repairs, a false success report, agent-error cleanup, and rejection of duplicate dispatch. A separate test covered repository setup failure. All 66 tests passed, Ruff passed, the mock CLI demo printed its verified one-line patch, and the final labeled-container check returned zero IDs. Next is milestone 2.5.

### 2026-11-27 — Event persistence

Completed milestone 2.3. Each SQLite event insert allocates the next sequence number for its task. Status changes and their events commit or roll back together. History reads return ascending sequence numbers and accept an exclusive `after_seq` cursor. Four concurrent writers appended 20 distinct events to one task with sequences 1 through 20. Tests also verified task isolation, rejected transitions, and rollback. All 61 tests passed and Ruff passed lint and formatting. Next is milestone 2.4.

### 2026-11-27 — Task state machine

Completed milestone 2.2. `transition_status(session, task_id, new_status)` checks the stored state and updates the row atomically in the caller's transaction. Entering `starting` sets the start time, and entering a terminal state sets the finish time. The table includes the cancellation edges in DESIGN.md for future callers. SQLite tests covered all 36 state pairs, a stale session, rollback, an unknown destination and a missing task. All 59 tests passed and Ruff passed lint and formatting. Next is milestone 2.3.

### 2026-11-27 — SQLite storage

Completed milestone 2.1 using the approved SQLAlchemy dependency from D-05. Verified that a queued task and its JSON event survived closing and reopening the database and repeating schema setup. Tested foreign keys, positive sequence numbers, and uniqueness of sequence numbers within each task. The initialization command succeeded, all 22 tests passed, and Ruff passed lint and formatting. Next is milestone 2.2.

### 2026-11-27 — Phase 1 exit

The approved OpenRouter free-tier run repaired division in one line. Step 5 wrote the fix using `nvidia/nemotron-3.5-super-vl:free`. Six calls used 6,232 input tokens and 461 output tokens. All four original tests passed in the independent container. Milestone 1.5 is complete. Next is 2.1.

<details>
<summary>Live demo command and output (exit 0)</summary>

```text
make demo
.venv/Scripts/python.exe scripts/demo.py
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "started", "data": {"provider": "openai_compatible", "model": "openrouter/free"}}
baseline: 3 passed, 1 failed
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "model_response", "data": {"step": 1, "model": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "input_tokens": 797, "output_tokens": 39}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_call", "data": {"id": "call-0b2dfe5c-ade4-42ee-aaf8-d391e49a9ece", "name": "list_dir"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_result", "data": {"id": "call-0b2dfe5c-ade4-42ee-aaf8-d391e49a9ece", "exit_code": 0, "output": ".pytest_cache/\n.tmp/\nREADME.md\ncalculator.py\nmanifest.json\ntests/\n", "truncated": false}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "model_response", "data": {"step": 2, "model": "nvidia/nemotron-3-ultra-550b-a55b:free", "input_tokens": 894, "output_tokens": 37}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_call", "data": {"id": "call-4cdc5794-5846-4c31-9c8d-f3bdf04f81a6", "name": "read_file"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_result", "data": {"id": "call-4cdc5794-5846-4c31-9c8d-f3bdf04f81a6", "exit_code": 0, "output": "def add(left: float, right: float) -> float:\n    return left + right\n\n\ndef subtract(left: float, right: float) -> float:\n    return left - right\n\n\ndef multiply(left: float, right: float) -> float:\n    return left * right\n\n\ndef divide(left: float, right: float) -> float:\n    return left // right\n", "truncated": false}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "model_response", "data": {"step": 3, "model": "baidu/ernie-5.5-flash-preview:free", "input_tokens": 796, "output_tokens": 30}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_call", "data": {"id": "call_94f2bdcc104b4f25bd5db83e", "name": "list_dir"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_result", "data": {"id": "call_94f2bdcc104b4f25bd5db83e", "exit_code": 0, "output": "test_calculator.py\n", "truncated": false}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "model_response", "data": {"step": 4, "model": "liquid/lfm-3-1.7b:free", "input_tokens": 802, "output_tokens": 30}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_call", "data": {"id": "call_97deef40de2e4b4a88c0c4df", "name": "read_file"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_result", "data": {"id": "call_97deef40de2e4b4a88c0c4df", "exit_code": 0, "output": "from calculator import add, divide, multiply, subtract\n\n\ndef test_add() -> None:\n    assert add(-2, 5) == 3\n\n\ndef test_subtract() -> None:\n    assert subtract(4, 9) == -5\n\n\ndef test_multiply() -> None:\n    assert multiply(-3, 4) == -12\n\n\ndef test_divide() -> None:\n    assert divide(7, 2) == 3.5\n", "truncated": false}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "model_response", "data": {"step": 5, "model": "nvidia/nemotron-3.5-super-vl:free", "input_tokens": 1308, "output_tokens": 289}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "reasoning", "data": {"text": "The bug is clear: `divide` uses floor division `//` instead of true division `/`, so `divide(7, 2)` returns `3` instead of `3.5`. The other three operations match the tests. Let me fix `divide`.\n"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_call", "data": {"id": "call-b6c61513-d389-44b0-bfca-013612400a7c", "name": "write_file"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_result", "data": {"id": "call-b6c61513-d389-44b0-bfca-013612400a7c", "exit_code": 0, "output": "File written", "truncated": false}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "model_response", "data": {"step": 6, "model": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "input_tokens": 1635, "output_tokens": 36}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "tool_call", "data": {"id": "call-f563cec3-7d49-435f-8bf7-3529c04a550b", "name": "run_command"}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "terminal_output", "data": {"id": "call-f563cec3-7d49-435f-8bf7-3529c04a550b", "exit_code": 0, "output": "....                                                                     [100%]\n4 passed in 0.01s\n", "truncated": false}}
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "agent_stopped", "data": {"reason": "tests_passed", "steps": 6, "input_tokens": 6232, "output_tokens": 461}}
independent check: 4 passed, 0 failed
{"task_id": "ca8de63d63244c9897802f94ada29158", "type": "done", "data": {"tests_passed": 4}}
diff --git a/calculator.py b/calculator.py
index cbecd8d..739a89b 100644
--- a/calculator.py
+++ b/calculator.py
@@ -11,4 +11,4 @@ def multiply(left: float, right: float) -> float:


 def divide(left: float, right: float) -> float:
-    return left // right
+    return left / right
```

</details>

### Template
```
### YYYY-MM-DD
- Did: ...
- Milestones completed: ...
- Tests: passing / failing (details)
- Decisions made: (also record in DECISIONS.md)
- Left off at: ...
- Next: ...
```

### 2026-11-27
- Added per-call model reporting. Verified routed model IDs with an intercepted SDK response and printed three scripted model events during a live Docker mock demo. The independent calculator check passed 4/4. All 20 project tests and lint passed. Automatic approval review blocked the hosted demo before any OpenRouter request.

### 2026-11-27
- Switched the local demo configuration to OpenRouter free routing and verified the effective endpoint and model offline. No hosted request was made. Milestone 1.5 remains open.

### 2026-11-23
- Did: Implemented the bounded calculator-repair loop, task-tagged in-memory events, and `make demo`. The final test run uses a separate container and a fresh copy of the original test suite.
- Verification: `make test` passed all 20 tests and `make lint` passed. With `$env:LLM_PROVIDER='mock'`, `make demo` reported `baseline: 3 passed, 1 failed`, `tests_passed` after three scripted calls, and `independent check: 4 passed, 0 failed`. The diff changed only `return left // right` to `return left / right`.
- Finding: Disabling Git's Windows CRLF conversion for the demo archive preserves the committed line endings and keeps the patch to one line.
- Milestones completed: None. 1.5 and Phase 1 await the real-provider run.

### 2026-11-23
- Did: Added tool schemas and dispatch for listing, reading, searching, writing, and running commands. Chose the planned whole-file write operation for edits.
- Milestones completed: 1.4.
- Tests: Rebuilt the sandbox image and exercised all five tools against the calculator demo. Checked literal search, file round trips, workspace boundaries, output truncation, and the planted pytest failure. `make test` passed all 13 tests with zero skips, `make lint` passed, and zero labeled containers remained.
- Next: Present the 1.5 plan for approval.

### 2026-11-23
- Did: Implemented the common LLM interface, scripted mock, environment-based factory, and OpenAI-compatible client. Added token accounting, bounded rate-limit retries, and a single-request provider smoke test.
- Milestones completed: 1.3.
- Tests: `make setup`, `make test` (11 passed), and `make lint` passed. Separately checked the no-key and opt-in guards and the smoke assertion with an intercepted tool-call response. No live provider request or quota use.
- Decisions made: Approved the OpenAI Python SDK for D-14's compatible adapter.
- Next: Milestone 1.4.

### 2026-11-23
- Did: Implemented the Docker sandbox image, lifecycle, workspace file and archive operations, command deadlines, head/tail output cap, orphan cleanup helper, and Docker verifier mode.
- Milestones completed: 1.2.
- Tests: Docker Desktop Engine 28.5.2 (linux/amd64), `make sandbox-image` succeeded, `make test` returned three passes with zero skips, and `make lint` passed. Both verifier modes produced the four expected results above. A final `docker ps -a --filter label=codeharness=1 -q` returned no IDs.
- Findings: The SDK uploaded a tar into an anonymous volume on a read-only root filesystem. UID 10001 could modify the uploaded file. The conditional D-17 fallback was unnecessary. Windows setup now reuses the virtual environment after an attempted recreation hit a locked interpreter.
- Left off at: The sandbox survived the process-group timeout test and the integration test confirmed removal of its container and anonymous volume.
- Next: Milestone 1.3.

### 2026-11-23
- Did: Added the calculator and date-range demos, README prompts, manifests with pytest node IDs, external reference patches, and a local verifier.
- Milestones completed: 1.1.
- Tests: The verifier confirmed each declared failure and all nine tests passed after the respective one-line fixes. The backend test and both Ruff checks passed.
- Decisions made: D-16 permits host verification on temporary copies of our committed fixtures and reference fixes. User repos and agent-edited task code run only in sandboxes.
- Left off at: Both fixtures are ready for sandbox testing.
- Next: Milestone 1.2.

### 2026-11-23
- Did: Created the package and directory skeleton, local Make targets, pytest and Ruff configuration, and example environment. Verified Git ignores local secrets, the virtual environment, and tool caches.
- Milestones completed: 1.0.
- Tests: `make setup` succeeded, `make test` reported one pass, and `make lint` passed both Ruff checks. Verified the `make demo` status message.
- Decisions made: Use native PowerShell and a Python 3.11 virtual environment for development checks (D-15).
- Left off at: The project skeleton is ready. The demo repository directory contains only its Git placeholder.
- Next: Milestone 1.1, demo repositories.

---

## Note on optional work

Milestones marked "(Optional)" in PLAN.md (4.3, 4.5a, 4.5b, 4.6) are done only after all
non-optional Phase 4 milestones, and only if the user confirms. Do not start them earlier.
