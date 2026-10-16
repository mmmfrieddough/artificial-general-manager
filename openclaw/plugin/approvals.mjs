// The owner's approvals for later, kept in a workspace file the agent writes.
// The release injects only its own bootstrap file names, so this is how the file
// reaches every turn, and reaching it here rather than through the transcript is
// what keeps compaction from dropping one.

import { readFileSync } from "node:fs";
import { join } from "node:path";

export const FILE = "APPROVALS.md";

const EXPIRES = /^expires:\s*(.+?)\s*$/im;
const INSTANT = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/;

// An entry is shown while its expiry is ahead or `never`. One whose expiry is
// missing or unreadable is left out with the expired ones: authority nobody can
// tell the end of is not authority to show.
function live(entry, now) {
  const expires = EXPIRES.exec(entry)?.[1];
  if (expires === undefined) return false;
  if (expires.toLowerCase() === "never") return true;
  return INSTANT.test(expires) && Date.parse(expires) > now;
}

// Entries are the file's `## ` sections. Anything above the first one is the
// seed's placeholder or the agent's own preamble, and authorizes nothing.
export function liveApprovals(text, now = Date.now()) {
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
