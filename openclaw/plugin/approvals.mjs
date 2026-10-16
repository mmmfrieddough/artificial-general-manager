// The owner's approvals for later, kept in a workspace file the agent writes.
// The release injects only its own bootstrap files, so this one reaches the
// prompt through here.

import { readFileSync } from "node:fs";
import { join } from "node:path";

import { OFFSET } from "./jobs.mjs";

const FILE = "APPROVALS.md";

const EXPIRES = /^expires:\s*(.+?)\s*$/im;

// A missing or unreadable expiry hides the entry like a past one: authority
// with no knowable end is not shown.
function live(entry, now) {
  const expires = EXPIRES.exec(entry)?.[1];
  if (expires === undefined) return false;
  if (expires.toLowerCase() === "never") return true;
  return OFFSET.test(expires) && Date.parse(expires) > now;
}

// Entries are the file's `## ` sections. Anything above the first one is the
// seed's placeholder or the agent's own preamble, and authorizes nothing.
export function liveApprovals(text, now) {
  return text
    .split(/^(?=## )/m)
    .filter((section) => section.startsWith("## ") && live(section, now))
    .map((section) => section.trim());
}

export function approvalsContext(workspace, now = Date.now()) {
  let text = "";
  try {
    text = readFileSync(join(workspace, FILE), "utf8");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  const entries = liveApprovals(text, now);
  return `# Approvals in force, from ${FILE}\n\n${entries.length ? entries.join("\n\n") : "None."}`;
}
