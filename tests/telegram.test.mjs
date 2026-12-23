import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { resolveInboundDebounceMs } from "openclaw/plugin-sdk/channel-inbound-debounce";

test("Telegram skips the grouping delay even when other channels wait", () => {
  const config = new URL("../openclaw/config/openclaw.json", import.meta.url);
  const cfg = JSON.parse(readFileSync(config, "utf8"));
  cfg.messages.inbound.debounceMs = 300;
  assert.equal(resolveInboundDebounceMs({ cfg, channel: "telegram" }), 0);
  assert.equal(resolveInboundDebounceMs({ cfg, channel: "webchat" }), 300);
});
