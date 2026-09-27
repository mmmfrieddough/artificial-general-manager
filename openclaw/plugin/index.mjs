#!/usr/bin/env node
// Run it to print the length of what this contributes to a turn, which is what
// the deploy's context probe holds the assembled prompt against.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { assembleCore } from "./mechanics.mjs";

const REPOSITORY = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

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
  description: "Puts the strategy and the ESPN mechanics core in front of every turn.",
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
  },
};

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  process.stdout.write(`${systemContext().length}\n`);
}
