import assert from "node:assert/strict";
import test from "node:test";
import { ansiRuns } from "../src/ansi.js";

test("terminal colors and emphasis reset without changing adjacent text", () => {
  const runs = ansiRuns("result: \x1b[1;32mPASS\x1b[0m\n");
  assert.deepEqual(runs.map(run => run.text), ["result: ", "PASS", "\n"]);
  assert.equal(runs[1].style.fontWeight, "bold");
  assert.ok(runs[1].style.color);
  assert.deepEqual(runs[0].style, {});
  assert.deepEqual(runs[2].style, {});
});

test("strip non-display controls and leave markup as plain text", () => {
  const text = "\x1b[2K\x1b]8;;https://example.com\x07<tag>\x1b]8;;\x07";
  assert.deepEqual(ansiRuns(text), [{ text: "<tag>", style: {} }]);
});
