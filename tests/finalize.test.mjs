// The agent's final answer is the reply, with no hidden turn after it.
import assert from "node:assert/strict";
import test from "node:test";

import plugin from "../openclaw/plugin/index.mjs";

test("every natural final answer is finalized", async () => {
  const handlers = [];
  plugin.register({
    rootDir: ".",
    logger: { warn() {} },
    pluginConfig: {},
    on: (event, handler) => event === "before_agent_finalize" && handlers.push(handler),
    registerService() {},
    registerTool() {},
  });
  assert.equal(handlers.length, 1);
  assert.deepEqual(await handlers[0]({}, { runId: "run" }), { action: "finalize" });
});
