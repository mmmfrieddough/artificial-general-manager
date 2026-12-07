// A handler that keeps failing is invisible unless the plugin records it: the
// release runs the turn without it and the agent answers as usual.
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { RECORD, recordBuild, recordRun, recordedHooks } from "../openclaw/plugin/outcomes.mjs";

const none = new Set();

function scratch() {
  return mkdtempSync(join(tmpdir(), "agm-outcomes-"));
}

function read(dir) {
  return JSON.parse(readFileSync(join(dir, RECORD), "utf8"));
}

// The plugin API as the release hands it over, keeping what is registered.
function plugin(dir, warned = []) {
  const registered = {};
  const api = {
    runtime: { state: { resolveStateDir: () => dir } },
    logger: { warn: (line) => warned.push(line) },
    on: (hook, handler, options) => {
      registered[hook] = { handler, options };
    },
  };
  return { hooks: recordedHooks(api), registered };
}

test("only the latest builds are kept", () => {
  const dir = scratch();
  for (let n = 0; n < 25; n += 1) recordBuild(join(dir, RECORD), { at: n, seconds: 1, limit: 14, outcome: "built" }, none);
  const builds = read(dir).builds;
  assert.equal(builds.length, 20);
  assert.deepEqual([builds[0].at, builds.at(-1).at], [5, 24]);
});

test("a turn the release retries is one build, kept as its latest attempt", () => {
  const dir = scratch();
  const path = join(dir, RECORD);
  recordBuild(path, { at: 1, seconds: 14, limit: 14, outcome: "timed out", run: "a" }, none);
  recordBuild(path, { at: 2, seconds: 14, limit: 14, outcome: "timed out", run: "a" }, none);
  recordBuild(path, { at: 3, seconds: 2, limit: 14, outcome: "built", run: "b" }, none);
  assert.deepEqual(read(dir).builds.map((build) => [build.run, build.at]), [["a", 2], ["b", 3]]);
});

test("a build drops the count of a handler the plugin no longer registers", () => {
  const dir = scratch();
  const path = join(dir, RECORD);
  recordRun(path, "renamed", true);
  recordRun(path, "approvals", true);
  recordBuild(path, { at: 1, seconds: 1, limit: 14, outcome: "built" }, new Set(["approvals"]));
  assert.deepEqual(Object.keys(read(dir).handlers), ["approvals"]);
});

test("a handler's failures are counted by turn, and a success ends the run", () => {
  const dir = scratch();
  const path = join(dir, RECORD);
  recordRun(path, "approvals", true, "a");
  recordRun(path, "approvals", true, "a");
  recordRun(path, "approvals", true, "b");
  assert.equal(read(dir).handlers.approvals.failing, 2);
  recordRun(path, "approvals", false, "c");
  assert.equal(read(dir).handlers.approvals.failing, 0);
});

test("a handler that keeps succeeding writes nothing", () => {
  const dir = scratch();
  recordRun(join(dir, RECORD), "cookie masking", false);
  assert.equal(existsSync(join(dir, RECORD)), false);
});

test("a recorded handler keeps a synchronous result synchronous and a thrown error thrown", async () => {
  const dir = scratch();
  const { hooks, registered } = plugin(dir);
  hooks.on("before_message_write", "sync", () => 7);
  hooks.on("before_dispatch", "throws", () => { throw new Error("EISDIR"); });
  hooks.on("before_prompt_build", "async", async () => 8, { timeoutMs: 30_000 });
  hooks.on("cron_reconciled", "rejects", async () => { throw new Error("ENOENT"); });

  assert.equal(registered.before_message_write.handler({}, {}), 7);
  assert.throws(() => registered.before_dispatch.handler({}, {}), /EISDIR/);
  assert.equal(await registered.before_prompt_build.handler({}, {}), 8);
  await assert.rejects(registered.cron_reconciled.handler({}, {}), /ENOENT/);

  assert.deepEqual(registered.before_prompt_build.options, { timeoutMs: 30_000 });
  assert.deepEqual(Object.keys(read(dir).handlers).sort(), ["rejects", "throws"]);
});

test("a failure is logged with its handler, since the release does not log every hook's", () => {
  const warned = [];
  const { hooks, registered } = plugin(scratch(), warned);
  hooks.on("cron_reconciled", "wake", () => { throw new Error("cron unavailable"); });
  assert.throws(() => registered.cron_reconciled.handler({}, {}));
  assert.deepEqual(warned, ["agm-context: the wake handler failed: cron unavailable"]);
});

test("a record that cannot be written costs a warning, not the handler", () => {
  const blocked = join(scratch(), "file");
  writeFileSync(blocked, "");
  const warned = [];
  const { hooks } = plugin(blocked, warned);

  hooks.build({ at: 0, seconds: 1, limit: 14, outcome: "built" });

  assert.equal(warned.length, 1);
  assert.match(warned[0], /no outcome recorded for the health check/);
});

test("a record the plugin cannot parse is started again rather than kept", () => {
  const dir = scratch();
  const { hooks } = plugin(dir);
  hooks.build({ at: 1, seconds: 1, limit: 14, outcome: "built" });
  writeFileSync(join(dir, RECORD), "{");
  hooks.build({ at: 2, seconds: 1, limit: 14, outcome: "failed" });
  assert.deepEqual(read(dir).builds.map((build) => build.at), [2]);
});
