// A turn whose reference could not be had says so rather than arriving without it.
import assert from "node:assert/strict";
import { mkdtempSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import plugin from "../openclaw/plugin/index.mjs";
import { REFERENCE_BUDGET_MS, latestFor, latestRendering, referenceContext, unavailable } from "../openclaw/plugin/reference.mjs";

const quiet = { warn() {} };

const none = () => { throw new Error("ENOENT"); };

test("the release is asked to wait for the reference as long as its budget", () => {
  const registered = [];
  plugin.register({
    rootDir: ".",
    logger: quiet,
    pluginConfig: {},
    on: (event, _handler, options) => registered.push([event, options?.timeoutMs]),
    registerService() {},
    registerTool() {},
  });
  assert.deepEqual(
    registered.filter(([, timeoutMs]) => timeoutMs !== undefined),
    [["before_prompt_build", REFERENCE_BUDGET_MS]],
  );
});

test("the renderer's output is the reference", async () => {
  assert.equal(await referenceContext(none, async () => ({ stdout: "LEAGUE\n" }), quiet, () => {}), "LEAGUE\n");
});

test("a rendering that is ready is the reference, and the turn renders nothing", async () => {
  const builds = [];
  const render = () => assert.fail("rendered in the turn");
  assert.equal(await referenceContext(() => "READY\n", render, quiet, (build) => builds.push(build)), "READY\n");
  assert.deepEqual(builds.map((build) => build.outcome), ["built"]);
});

test("a turn the system starts renders its own, and nothing is logged about it", async () => {
  const logger = { warn: () => assert.fail("warned") };
  const event = latestFor({ inputProvenance: { kind: "internal_system", sourceTool: "fantasy-events" } });
  assert.equal(await referenceContext(event, async () => ({ stdout: "OWN\n" }), logger, () => {}), "OWN\n");
  assert.equal(typeof latestFor({}), "function");
  assert.equal(typeof latestFor({ inputProvenance: { kind: "external_user" } }), "function");
});

test("a rendering the service has stopped replacing is not used", () => {
  const directory = mkdtempSync(join(tmpdir(), "reference-"));
  const path = join(directory, "reference.txt");
  assert.throws(() => latestRendering(directory), /ENOENT/);
  writeFileSync(path, "LEAGUE\n");
  assert.equal(latestRendering(directory), "LEAGUE\n");
  const old = Date.now() / 1000 - 11 * 60;
  utimesSync(path, old, old);
  assert.throws(() => latestRendering(directory), /11 minutes old/);
});

test("a rendering from before the installed login is not used", () => {
  const directory = mkdtempSync(join(tmpdir(), "reference-"));
  const path = join(directory, "reference.txt");
  const login = join(directory, "espn-credentials.json");
  writeFileSync(path, "NO LOGIN\n");
  writeFileSync(login, "{}");
  const now = Date.now() / 1000;
  utimesSync(path, now - 2, now - 2);
  utimesSync(login, now - 1, now - 1);
  assert.throws(() => latestRendering(directory), /before the league or login/);
  utimesSync(path, now, now);
  assert.equal(latestRendering(directory), "NO LOGIN\n");
});

test("the render is stopped before the release stops waiting for it", async () => {
  let given;
  await referenceContext(none, async (timeout) => {
    given = timeout;
    return { stdout: "" };
  }, quiet, () => {});
  assert.ok(given < REFERENCE_BUDGET_MS);
});

test("a render that ran out of time or failed leaves a notice in its place", async () => {
  const killed = Object.assign(new Error("Command failed"), { killed: true });
  const failed = new Error("spawn fantasy-reference ENOENT");
  const warned = [];
  const logger = { warn: (line) => warned.push(line) };

  assert.equal(await referenceContext(none, async () => { throw killed; }, logger, () => {}), unavailable("timed out"));
  assert.equal(await referenceContext(none, async () => { throw failed; }, logger, () => {}), unavailable("failed"));
  assert.equal(warned.length, 4);
  assert.match(warned[3], /spawn fantasy-reference ENOENT/);
});

test("every build is recorded with its outcome, how long it took, and the stop it had", async () => {
  const builds = [];
  const record = (build) => builds.push(build);
  const killed = Object.assign(new Error("Command failed"), { killed: true });

  await referenceContext(none, async () => ({ stdout: "LEAGUE\n" }), quiet, record);
  await referenceContext(none, async () => { throw killed; }, quiet, record);
  await referenceContext(none, async () => { throw new Error("exit 1"); }, quiet, record);

  assert.deepEqual(builds.map((build) => build.outcome), ["built", "timed out", "failed"]);
  for (const build of builds) {
    assert.ok(build.seconds >= 0 && build.limit > 0 && build.limit * 1000 < REFERENCE_BUDGET_MS);
    assert.ok(Math.abs(build.at - Date.now() / 1000) < 60);
  }
});

test("a render that ends after the release stopped waiting is recorded as timed out", async () => {
  const builds = [];
  const gone = { assertActive: () => { throw new Error("prompt hook invocation is no longer active"); } };

  await referenceContext(none, async () => ({ stdout: "LEAGUE\n" }), quiet, (build) => builds.push(build), gone);

  assert.deepEqual(builds.map((build) => build.outcome), ["timed out"]);
});
