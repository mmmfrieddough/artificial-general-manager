// What reaches the prompt from this file is the only authority the agent holds
// beyond the contract, so an entry shown past its expiry is one acted on.
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { approvalsContext, liveApprovals } from "../openclaw/plugin/approvals.mjs";

const NOW = Date.parse("2026-10-16T20:00:00Z");

function entry(name, expires) {
  return `## ${name}\nowner: "do it"\n${expires === undefined ? "" : `expires: ${expires}\n`}`;
}

test("an entry is shown until its expiry and not after", () => {
  const text = entry("ahead", "2026-10-16T16:30:00-04:00") + entry("behind", "2026-10-16T19:59:00Z");
  assert.deepEqual(liveApprovals(text, NOW).map((e) => e.split("\n")[0]), ["## ahead"]);
});

test("standing authority never expires", () => {
  assert.equal(liveApprovals(entry("standing", "never"), NOW).length, 1);
});

test("an expiry that is missing or unreadable hides the entry", () => {
  for (const expires of [undefined, "Sunday", "2026-10-18", "2026-10-18T12:00:00"]) {
    assert.deepEqual(liveApprovals(entry("bad", expires), NOW), [], String(expires));
  }
});

test("text above the first entry is never shown", () => {
  assert.deepEqual(liveApprovals("No approvals recorded yet.\nexpires: never\n", NOW), []);
});

test("a workspace without the file has no approvals in force", () => {
  const workspace = mkdtempSync(join(tmpdir(), "approvals-"));
  assert.match(approvalsContext(workspace, NOW), /None\.$/);
  writeFileSync(join(workspace, "APPROVALS.md"), entry("ahead", "never"));
  assert.match(approvalsContext(workspace, NOW), /## ahead/);
});
