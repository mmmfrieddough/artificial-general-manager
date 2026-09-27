// Asserts that the agent configuration still compacts after the reply is
// delivered rather than inside the turn, at a threshold inside the intended
// utilization band, by running the pinned release's own predicates rather than
// restating its arithmetic.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..", "..");
const dist = path.join(repo, "node_modules", "openclaw", "dist");
const configPath = path.join(repo, "openclaw", "config", "openclaw.json");

const LOWER_BAND = 0.9;
const UPPER_BAND = 0.95;

// The release ships one hashed chunk filename per build, so the modules are
// found by the source they contain rather than by a name that moves.
function loadModule(marker) {
  const matches = fs.readdirSync(dist)
    .filter((entry) => entry.endsWith(".mjs"))
    .filter((entry) => fs.readFileSync(path.join(dist, entry), "utf8").includes(marker));
  if (matches.length !== 1) {
    console.error(
      `compaction threshold: ${matches.length} release modules contain ${JSON.stringify(marker)}, expected 1. ` +
      "The release moved the predicate this check runs.",
    );
    process.exit(1);
  }
  return import(path.join(dist, matches[0]));
}

// Exports are single letters that change per build, so each one is picked by
// the body of the function rather than by the name it was exported under.
function pickExport(module, marker, label) {
  const matches = Object.values(module)
    .filter((value) => typeof value === "function" && value.toString().includes(marker));
  if (matches.length !== 1) {
    console.error(
      `compaction threshold: ${matches.length} exports match ${label}, expected 1. ` +
      "The release changed the predicate this check runs.",
    );
    process.exit(1);
  }
  return matches[0];
}

const settingsModule = await loadModule("function resolveEffectiveCompactionMode");
const compactionModule = await loadModule("function shouldCompact");

const resolveEffectiveCompactionMode = pickExport(
  settingsModule, 'compaction?.mode === "safeguard"', "resolveEffectiveCompactionMode",
);
const applyAgentCompactionSettingsFromConfig = pickExport(
  settingsModule, "getCompactionReserveTokens()", "applyAgentCompactionSettingsFromConfig",
);
const isSilentOverflowProneModel = pickExport(
  settingsModule, "zai-native", "isSilentOverflowProneModel",
);
const applyAgentAutoCompactionGuard = pickExport(
  settingsModule, "shouldDisableAgentAutoCompaction({", "applyAgentAutoCompactionGuard",
);
const shouldCompact = pickExport(
  compactionModule, "contextWindow - settings.reserveTokens", "shouldCompact",
);

const cfg = JSON.parse(fs.readFileSync(configPath, "utf8"));
const defaults = cfg.agents?.defaults ?? {};
const compaction = defaults.compaction ?? {};
const failures = [];

// The reserve stopped being configurable in 2026.9: the release raises the
// runtime's own value to a floor of its own and caps it at a quarter of the
// window, so a value here is rejected by config validation rather than read.
if (compaction.reserveTokens !== undefined) {
  failures.push(
    "compaction.reserveTokens is set. The release no longer accepts it, and config validation " +
    "rejects the whole configuration rather than ignoring the key.",
  );
}
if (defaults.contextEngine !== undefined) {
  failures.push(
    "a context engine is configured. One that owns compaction takes it away from the release's " +
    "maintenance after delivery.",
  );
}
if (compaction.enabled === false) {
  failures.push(
    "compaction.enabled is false, which turns off compaction after delivery. Every compaction then " +
    "waits for the next message and runs in front of it.",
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

const mode = resolveEffectiveCompactionMode(cfg);
let enabled = true;
applyAgentAutoCompactionGuard({
  settingsManager: { setCompactionEnabled: (value) => { enabled = value; } },
  compactionMode: mode,
  silentOverflowProneProvider: isSilentOverflowProneModel({ provider, modelId, baseUrl: providerCfg.baseUrl }),
});
// The check inside the turn runs after the answer is written but before it is
// delivered, and under the model idle watchdog, so a slow summary holds the
// reply or loses it. Safeguard mode switches it off and leaves compaction to
// the maintenance that runs once the reply is out.
if (enabled) {
  failures.push(
    `compaction.mode "${compaction.mode}" resolves to "${mode}", which compacts inside the turn, ` +
    "in front of the reply, instead of after delivery.",
  );
}

// The effective reserve comes from the release against this route's budget,
// which is the quantity the threshold is actually computed from.
let stored = {};
const settingsManager = {
  getCompactionReserveTokens: () => stored.reserveTokens ?? 16384,
  getCompactionKeepRecentTokens: () => stored.keepRecentTokens ?? 20000,
  getCompactionEnabled: () => stored.enabled ?? true,
  setCompactionEnabled: (value) => { stored.enabled = value; },
  applyOverrides: ({ compaction: overrides }) => { stored = { ...stored, ...overrides }; },
};
const applied = applyAgentCompactionSettingsFromConfig({
  cfg, settingsManager, contextTokenBudget: budget,
});
const reserveTokens = applied.compaction.reserveTokens;

// Maintenance compacts at the window less the same reserve. Its own threshold
// function is not exported, so the agent core's predicate supplies the
// arithmetic they share.
let firesAt = null;
const settings = { enabled: true, reserveTokens };
for (let tokens = 0; tokens <= budget; tokens += 1) {
  if (shouldCompact(tokens, budget, settings)) { firesAt = tokens; break; }
}
const ratio = firesAt === null ? null : firesAt / budget;
if (ratio === null) {
  failures.push("compaction never fires below the route budget.");
} else if (ratio < LOWER_BAND || ratio > UPPER_BAND) {
  failures.push(
    `compaction fires at ${firesAt} of ${budget} tokens (${(ratio * 100).toFixed(1)}%), ` +
    `outside the intended ${LOWER_BAND * 100} to ${UPPER_BAND * 100}% band.`,
  );
}

if (failures.length > 0) {
  for (const failure of failures) console.error(`compaction threshold: ${failure}`);
  process.exit(1);
}
console.log(
  `compaction threshold: ${defaults.model} mode=${mode}, compacts after delivery, ` +
  `reserve ${reserveTokens}, fires at ${firesAt} of ${budget} tokens ` +
  `(${((firesAt / budget) * 100).toFixed(1)}%).`,
);
