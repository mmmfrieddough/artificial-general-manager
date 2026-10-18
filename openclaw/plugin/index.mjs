#!/usr/bin/env node
// Run it with the workspace to print the length of the system context its
// synchronous handlers contribute to a turn, the approvals included, which is
// what the deploy's context probe holds the assembled prompt against.

import { execFile } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

import { approvalsContext } from "./approvals.mjs";
import { cookieNote, installFromMessage, installPair, maskMessage } from "./cookies.mjs";
import { TOOL, convergeWake, jobsTool } from "./jobs.mjs";
import { assembleCore } from "./mechanics.mjs";
import { REFERENCE_BUDGET_MS, referenceContext } from "./reference.mjs";

const SCHEDULER = Symbol.for("agm-context.scheduler");

const REPOSITORY = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

const run = promisify(execFile);

// The runtime prepends this under a header of its own, so it is bound by no
// bootstrap file cap and keeps no filename. The mechanics lead because they are
// what the strategy is applied to, and the strategy then sits next to the
// operating contract the runtime injects below it.
export function systemContext(repository = REPOSITORY) {
  const strategy = readFileSync(join(repository, "knowledge", "strategy.md"), "utf8");
  return `${assembleCore(repository)}\n\n${strategy.trim()}`;
}

export default {
  id: "agm-context",
  name: "AGM context",
  description:
    "Puts the strategy, the ESPN mechanics core, the owner's approvals in force, and the current fantasy reference in front of every turn, keeps the agent's scheduled jobs, and takes the owner's ESPN cookies outside the conversation.",
  register(api) {
    // The release runs a copy of this directory and nothing beside it, so the
    // repository is found from `api.rootDir`, the directory the plugin was
    // configured from, rather than from this module's own location.
    const repository = join(api.rootDir, "..", "..");
    // Assembled per turn rather than once: it takes under a millisecond against
    // a 15,000 ms budget, and reading from disk each time means a corrected
    // module reaches the next turn rather than the next restart.
    api.on("before_prompt_build", () => ({
      prependSystemContext: systemContext(repository),
    }));
    // Read every turn so an entry leaves the prompt the moment it expires,
    // whatever the agent remembers to tidy.
    api.on("before_prompt_build", (_event, ctx) => ({
      appendSystemContext: approvalsContext(ctx.workspaceDir),
    }));
    // A handler of its own, because the release times each one out separately
    // and drops only its result: a reference that cannot be had costs a turn its
    // reference and not its mechanics. It runs as a turn is prepared rather than
    // before each model call, so every call after a tool result carries the same
    // snapshot. The command resolves from the Gateway's PATH.
    //
    // Appended to the system prompt after the approvals, rather than to the
    // turn's message: the provider reads cache back only to the end of an
    // earlier request sent whole, and a block that leaves its message once the
    // turn ends makes every earlier request differ from the next turn's.
    api.on(
      "before_prompt_build",
      async () => ({
        appendSystemContext: await referenceContext(
          (timeout) => run("fantasy-reference", { timeout }),
          api.logger,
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
    api.on("cron_reconciled", async (event) => {
      if (!event.enabled) return;
      const cron = scheduler();
      if (!cron) {
        api.logger.warn("agm-context: no scheduler to keep the reconciliation wake in");
        return;
      }
      await convergeWake(cron, api.pluginConfig.wakeEveryHours);
    });
    api.registerTool(jobsTool(scheduler), { name: TOOL });

    api.on("before_dispatch", installFromMessage(installPair, api.logger));
    api.on("before_prompt_build", (event) => {
      const note = cookieNote(event.prompt ?? "");
      return note && { prependContext: note };
    });
    // Synchronous, as the release requires of this hook.
    api.on("before_message_write", (event) => {
      const message = maskMessage(event.message);
      return message && { message };
    });
  },
};

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const synchronous = systemContext() + approvalsContext(process.argv[2]);
  process.stdout.write(`${synchronous.length}\n`);
}
