// Asserts that the agent configuration still produces a post-turn compaction
// trigger inside the intended utilization band, by running the pinned
// release's own predicates rather than restating its arithmetic.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..", "..");
const dist = path.join(repo, "node_modules", "openclaw", "dist");
const configPath = path.join(repo, "openclaw", "config", "openclaw.json");

const LOWER_BAND = 0.8;
const UPPER_BAND = 0.85;

const {
  a: resolveEffectiveCompactionMode,
  i: isSilentOverflowProneModel,
  n: applyAgentAutoCompactionGuard,
} = await import(path.join(dist, "agent-settings-D4-WKHhs.js"));
const { M: shouldCompact } = await import(path.join(dist, "proxy-BzhBz8iM.js"));

const cfg = JSON.parse(fs.readFileSync(configPath, "utf8"));
const defaults = cfg.agents?.defaults ?? {};
const compaction = defaults.compaction ?? {};
const failures = [];

// The release rewrites an absent mode to "safeguard" before the runtime sees
// it, so the line being there is part of what this check asserts.
if (compaction.mode === undefined) {
  failures.push(
    "compaction.mode is absent. The release rewrites an absent mode to \"safeguard\", " +
    "which switches the runtime's post-turn compaction off.",
  );
}
if (compaction.reserveTokensFloor !== undefined) {
  failures.push(
    "compaction.reserveTokensFloor is set. It is a floor under reserveTokens, and raising it " +
    "moves the pre-run check below the post-turn one, taking compaction back off the turn boundary.",
  );
}
if (defaults.contextEngine !== undefined) {
  failures.push(
    "a context engine is configured. One that owns compaction switches the runtime's post-turn " +
    "check off the same way safeguard does.",
  );
}

const [provider, ...rest] = String(defaults.model ?? "").split("/");
const modelId = rest.join("/");
const providerCfg = cfg.models?.providers?.[provider];
const modelCfg = providerCfg?.models?.find((entry) => entry.id === modelId);
if (!modelCfg) {
  console.error(`compaction threshold: agents.defaults.model "${defaults.model}" matches no configured model.`);
  process.exit(1);
}
const budget = modelCfg.contextTokens;
const reserveTokens = compaction.reserveTokens;

if (isSilentOverflowProneModel({ provider, modelId, baseUrl: providerCfg.baseUrl })) {
  failures.push(
    `the active model ${defaults.model} is silent-overflow-prone, which switches the runtime's ` +
    "post-turn check off regardless of mode.",
  );
}

const mode = resolveEffectiveCompactionMode(cfg);
let enabled = true;
applyAgentAutoCompactionGuard({
  settingsManager: { setCompactionEnabled: (value) => { enabled = value; } },
  compactionMode: mode,
  silentOverflowProneProvider: isSilentOverflowProneModel({ provider, modelId, baseUrl: providerCfg.baseUrl }),
});
if (!enabled) {
  failures.push(
    `compaction.mode "${compaction.mode}" resolves to "${mode}", which switches the runtime's ` +
    "post-turn compaction off. Every compaction then runs in front of an incoming message.",
  );
}

let firesAt = null;
if (enabled) {
  const settings = { enabled, reserveTokens };
  for (let tokens = 0; tokens <= budget; tokens += 1) {
    if (shouldCompact(tokens, budget, settings)) { firesAt = tokens; break; }
  }
  const ratio = firesAt === null ? null : firesAt / budget;
  if (ratio === null) {
    failures.push("the post-turn check never fires below the route budget.");
  } else if (ratio < LOWER_BAND || ratio > UPPER_BAND) {
    failures.push(
      `the post-turn check fires at ${firesAt} of ${budget} tokens (${(ratio * 100).toFixed(1)}%), ` +
      `outside the intended ${LOWER_BAND * 100} to ${UPPER_BAND * 100}% band.`,
    );
  }
}

if (failures.length > 0) {
  for (const failure of failures) console.error(`compaction threshold: ${failure}`);
  process.exit(1);
}
console.log(
  `compaction threshold: ${defaults.model} mode=${mode}, post-turn check enabled, ` +
  `fires at ${firesAt} of ${budget} tokens (${((firesAt / budget) * 100).toFixed(1)}%).`,
);
