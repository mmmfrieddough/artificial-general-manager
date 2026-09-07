#!/usr/bin/env node
// Run it to print the length of what this contributes to a turn, which is what
// the deploy's context probe holds the assembled prompt against.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { assembleCore } from "./mechanics.mjs";

const STRATEGY = join(
  dirname(fileURLToPath(import.meta.url)),
  "..",
  "..",
  "knowledge",
  "strategy.md",
);

// The runtime prepends this under a header of its own, so it is bound by no
// bootstrap file cap and keeps no filename. The mechanics lead because they are
// what the strategy is applied to, and the strategy then sits next to the
// operating contract the runtime injects below it.
export function systemContext() {
  return `${assembleCore()}\n\n${readFileSync(STRATEGY, "utf8").trim()}`;
}

export default {
  id: "agm-context",
  name: "AGM context",
  description: "Puts the strategy and the ESPN mechanics core in front of every turn.",
  register(api) {
    // Assembled per turn rather than once: it takes under a millisecond against
    // a 15,000 ms budget, and reading from disk each time means a corrected
    // module reaches the next turn rather than the next restart.
    api.on("before_prompt_build", () => ({ prependSystemContext: systemContext() }));
  },
};

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  process.stdout.write(`${systemContext().length}\n`);
}
