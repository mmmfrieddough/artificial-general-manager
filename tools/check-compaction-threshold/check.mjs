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
    "a context engine is configured. One that owns compaction switches the runtime's post-turn " +
    "check off the same way safeguard does.",
  );
}
if (compaction.provider !== undefined) {
  failures.push(
    "a compaction provider is configured. Setting one forces safeguard mode, which switches the " +
    "runtime's post-turn compaction off.",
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
  `reserve ${reserveTokens}, fires at ${firesAt} of ${budget} tokens ` +
  `(${((firesAt / budget) * 100).toFixed(1)}%).`,
);
