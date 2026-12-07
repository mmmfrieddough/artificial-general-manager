// A turn whose reference could not be had says so rather than arriving without it.
import assert from "node:assert/strict";
import test from "node:test";

import plugin from "../openclaw/plugin/index.mjs";
import { REFERENCE_BUDGET_MS, referenceContext, unavailable } from "../openclaw/plugin/reference.mjs";

const quiet = { warn() {} };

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
  assert.equal(await referenceContext(async () => ({ stdout: "LEAGUE\n" }), quiet), "LEAGUE\n");
});

test("the render is stopped before the release stops waiting for it", async () => {
  let given;
  await referenceContext(async (timeout) => {
    given = timeout;
    return { stdout: "" };
  }, quiet);
  assert.ok(given < REFERENCE_BUDGET_MS);
});

test("a render that ran out of time or failed leaves a notice in its place", async () => {
  const killed = Object.assign(new Error("Command failed"), { killed: true });
  const failed = new Error("spawn fantasy-reference ENOENT");
  const warned = [];
  const logger = { warn: (line) => warned.push(line) };

  assert.equal(await referenceContext(async () => { throw killed; }, logger), unavailable("timed out"));
  assert.equal(await referenceContext(async () => { throw failed; }, logger), unavailable("failed"));
  assert.equal(warned.length, 2);
  assert.match(warned[1], /ENOENT/);
});
