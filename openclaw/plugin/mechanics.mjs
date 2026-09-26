#!/usr/bin/env node
// Splits the ESPN mechanics handbook into the two halves the agent meets: the
// core, which this plugin puts in every prompt, and the modules behind it,
// which the workspace installs as files it reads on demand.
//
//   node mechanics.mjs               print the core, exactly as a turn gets it
//   node mechanics.mjs <directory>   write the modules the workspace installs

import { mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const REPOSITORY = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

const source = (repository) => join(repository, "knowledge", "espn-mechanics");

// A claim id resolves only in the evidence table `withoutEvidence` cuts, so an
// id reaching the agent points at nothing it holds. The state word stays: it
// marks its rule as disputed, observed, or inferred rather than documented.
const CLAIM = /(\n[ \t]*|[ \t]+)\[[A-Z]+-C\d+(?: · (\w+))?\]/g;

const TITLE = /^# (.+)/;
const CORE = "\n## Core mechanics\n";

const FRONTMATTER = "---\n";
const EVIDENCE = "\n## Evidence and unknowns\n";

/** The `modules:` sequence of `manifest.yaml`, in the order it concatenates.
 * Hand-parsed because nothing installs dependencies for this plugin on the
 * host: the deploy copies the tree and excludes `node_modules`. */
function manifest(from) {
  const listed = [];
  let inside = false;
  for (const line of readFileSync(join(from, "manifest.yaml"), "utf8").split("\n")) {
    if (!/^\s/.test(line) && line.trim()) inside = line.startsWith("modules:");
    if (!inside) continue;
    const named = line.match(/^\s+- id:\s*(\S+)$/);
    if (named) listed.push({ id: named[1] });
    const file = line.match(/^\s+file:\s*(\S+)$/);
    if (file) listed[listed.length - 1].file = file[1];
  }
  if (!listed.length) throw new Error(`${from}/manifest.yaml names no modules`);
  return listed;
}

function withoutFrontmatter(module, file) {
  if (!module.startsWith(FRONTMATTER)) throw new Error(`${file} has no frontmatter`);
  const end = module.indexOf(`\n${FRONTMATTER}`, FRONTMATTER.length);
  if (end < 0) throw new Error(`${file} has no frontmatter terminator`);
  return module.slice(end + 1 + FRONTMATTER.length);
}

function withoutEvidence(module) {
  const start = module.indexOf(EVIDENCE);
  if (start < 0) return module;
  const next = module.indexOf("\n## ", start + 1);
  return next < 0 ? module.slice(0, start) : module.slice(0, start) + module.slice(next);
}

/** Each module as the agent reads it. Whole spans come out and one label goes
 * on; no sentence is rewritten, which is what makes the result trustworthy
 * without anyone reading it. */
export function shippedModules(repository = REPOSITORY) {
  const from = source(repository);
  return manifest(from).map(({ id, file }) => ({
    id,
    file,
    text:
      withoutEvidence(withoutFrontmatter(readFileSync(join(from, file), "utf8"), file))
        .replace(CLAIM, (_whole, lead, state) => (state ? `${lead}[${state}]` : ""))
        .trim()
        // Modules cross-refer by this id, which is otherwise only in the
        // frontmatter just dropped, and the core carries the same label so a
        // reference in it names a file the agent can open.
        .replace(TITLE, (_whole, title) => `# ${title} (${id})`) + "\n",
  }));
}

/** What every turn carries: each module's authored core section, and nothing
 * below it. */
export function assembleCore(repository = REPOSITORY) {
  return shippedModules(repository)
    .map(({ text }) => {
      const start = text.indexOf(CORE);
      if (start < 0) throw new Error(`${text.match(TITLE)?.[1]} has no core section`);
      const next = text.indexOf("\n## ", start + 1);
      const core = next < 0 ? text.slice(start) : text.slice(start, next);
      return `${text.match(TITLE)[0]}\n${core.trim()}`;
    })
    .join("\n\n");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const target = process.argv[2];
  if (!target) {
    process.stdout.write(`${assembleCore()}\n`);
  } else {
    // Rebuilt rather than updated, so a module retired upstream leaves here too.
    rmSync(target, { recursive: true, force: true });
    mkdirSync(target, { recursive: true });
    for (const { file, text } of shippedModules()) writeFileSync(join(target, file), text);
    process.stdout.write(`${readdirSync(target).length} modules written to ${target}\n`);
  }
}
