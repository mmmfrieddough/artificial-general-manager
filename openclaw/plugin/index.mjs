import { execFile } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

import { approvalsContext } from "./approvals.mjs";
import { cookieNote, installFromMessage, installPair, maskMessage } from "./cookies.mjs";
import { dashboardHooks } from "./dashboard.mjs";
import { TOOL, convergeWake, jobsTool } from "./jobs.mjs";
import { assembleCore } from "./mechanics.mjs";
import { recordedHooks } from "./outcomes.mjs";
import { REFERENCE_BUDGET_MS, latestFor, referenceContext } from "./reference.mjs";

const SCHEDULER = Symbol.for("agm-context.scheduler");

const REPOSITORY = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

const run = promisify(execFile);

// The runtime prepends this under a header of its own, so it is bound by no
// bootstrap file cap and keeps no filename. The mechanics and the season model
// lead because they are what the strategy is applied to, and the strategy then
// sits next to the operating contract the runtime injects below it.
export function systemContext(repository = REPOSITORY) {
  const model = readFileSync(join(repository, "knowledge", "season-model.md"), "utf8");
  const strategy = readFileSync(join(repository, "knowledge", "strategy.md"), "utf8");
  return `${assembleCore(repository)}\n\n${model.trim()}\n\n${strategy.trim()}`;
}

export default {
  id: "agm-context",
  name: "AGM context",
  description:
    "Puts the ESPN mechanics core, the season model's description, the strategy, the owner's approvals in force, and the current fantasy reference in front of every turn, keeps the agent's scheduled jobs, and takes the owner's ESPN cookies outside the conversation.",
  register(api) {
    // The release runs a copy of this directory and nothing beside it, so the
    // repository is found from `api.rootDir`, the directory the plugin was
    // configured from, rather than from this module's own location.
    const repository = join(api.rootDir, "..", "..");
    const hooks = recordedHooks(api);
    // Assembled per turn rather than once: it takes under a millisecond against
    // a 15,000 ms budget, and reading from disk each time means a corrected
    // module reaches the next turn rather than the next restart.
    hooks.on("before_prompt_build", "strategy and mechanics", () => ({
      prependSystemContext: systemContext(repository),
    }));
    dashboardHooks(hooks, repository, process.env.AGM_DASHBOARD_IPV4, process.env.AGM_OWNER_TELEGRAM_ID);
    // Read every turn so an entry leaves the prompt the moment it expires,
    // whatever the agent remembers to tidy.
    hooks.on("before_prompt_build", "approvals", (_event, ctx) => ({
      appendSystemContext: approvalsContext(ctx.workspaceDir),
    }));
    // A handler of its own, because the release times each one out separately
    // and drops only its result: a reference that cannot be had costs a turn its
    // reference and not its mechanics. It runs as a turn is prepared rather than
    // before each model call, so every call after a tool result carries the same
    // snapshot. The command resolves from the Gateway's PATH.
    //
    // Last in the system context: the provider reads its cache back only to the
    // end of an earlier request the new one begins with whole, so a reference
    // unchanged from the last turn keeps the whole conversation cached.
    hooks.on(
      "before_prompt_build",
      "reference",
      async (_event, ctx) => ({
        appendSystemContext: await referenceContext(
          latestFor(ctx),
          (timeout) => run("fantasy-reference", { timeout }),
          api.logger,
          (build) => hooks.build({ ...build, run: ctx.runId }),
          ctx.hookInvocation,
        ),
      }),
      { timeoutMs: REFERENCE_BUDGET_MS },
    );

    // A service is what the release hands its scheduler to, and only while it
    // runs. The release builds a turn's tools from another load of this module
    // than the one whose service it started, so the handle is kept on the
    // process rather than in this closure, where the tool would never see it.
    api.registerService({
      id: "agm-jobs",
      start(ctx) {
        globalThis[SCHEDULER] = () => ctx.getCron?.();
      },
      stop() {
        delete globalThis[SCHEDULER];
      },
    });
    const scheduler = () => globalThis[SCHEDULER]?.();
    hooks.on("cron_reconciled", "wake", async (event) => {
      if (!event.enabled) return;
      const cron = scheduler();
      if (!cron) {
        api.logger.warn("agm-context: no scheduler to keep the reconciliation wake in");
        return;
      }
      await convergeWake(cron, api.pluginConfig.wakeEveryHours);
    });
    api.registerTool(jobsTool(scheduler), { name: TOOL });

    hooks.on("before_dispatch", "cookie install", installFromMessage(installPair, api.logger));
    hooks.on("before_prompt_build", "cookie note", (event) => {
      const note = cookieNote(event.prompt ?? "");
      return note && { prependContext: note };
    });
    // Synchronous, as the release requires of this hook.
    hooks.on("before_message_write", "cookie masking", (event) => {
      const message = maskMessage(event.message);
      return message && { message };
    });

    // The release follows a final answer that used a tool with a hidden turn of
    // its own, and Telegram delivers only a turn's last message, so that turn's
    // text replaces the answer. A plugin's `finalize` is read before it is sent.
    hooks.on("before_agent_finalize", "final answer", () => ({ action: "finalize" }));
  },
};
