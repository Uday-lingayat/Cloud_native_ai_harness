import assert from "node:assert/strict";
import test from "node:test";
import { createTask, listTasks } from "../src/api.js";

test("submit the selected repository and trimmed prompt, then read task history", async (t) => {
  const task = { id: "calculator", status: "queued" };
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json(task));
  assert.deepEqual(await createTask("demo_repos/buggy_calc", " Repair division "), task);
  const [path, options] = fetch.mock.calls[0].arguments;
  assert.equal(path, "/api/tasks");
  assert.equal(options.method, "POST");
  assert.equal(options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(options.body), { repo_url: "demo_repos/buggy_calc", prompt: "Repair division" });

  fetch.mock.mockImplementation(async () => Response.json([task]));
  const signal = new AbortController().signal;
  assert.deepEqual(await listTasks(signal), [task]);
  assert.deepEqual(fetch.mock.calls[1].arguments, ["/api/tasks", { signal }]);
});

test("surface HTTP failures to the workspace", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 503 }));
  await assert.rejects(listTasks(), /503/);
});
