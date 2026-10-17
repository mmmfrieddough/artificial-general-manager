// A cookie stored in a transcript is a working ESPN login for anyone who later
// reads the agent's database.
import assert from "node:assert/strict";
import { chmodSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import test from "node:test";

import { cookieNote, describe, findPair, installFromMessage, installPair, maskMessage } from "../openclaw/plugin/cookies.mjs";

const SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}";
const ESPN_S2 = `AEb${"Qx7Lm2%2B".repeat(36)}%3D`;
const DECODED = ESPN_S2.replaceAll("%2B", "+").replaceAll("%3D", "=");

const silent = { warn() {} };

// Each test sends its own value, since outcomes are remembered per value.
let sent = 0;
function fresh() {
  sent += 1;
  return `AE${String(sent).padStart(4, "0")}${"Qx7Lm2%2B".repeat(36)}`;
}

test("the pair is found however the owner phrased the message", () => {
  for (const text of [`${SWID} ${ESPN_S2}`, `espn_s2=${DECODED}\nSWID: ${SWID}`, `here: ${ESPN_S2} and ${SWID}.`]) {
    const pair = findPair(text);
    assert.equal(pair.swid, SWID, text.slice(0, 20));
    assert.ok(pair.espn_s2 === ESPN_S2 || pair.espn_s2 === DECODED);
  }
  assert.equal(findPair(`${SWID} and nothing else`), undefined);
  assert.equal(findPair("AEshort"), undefined);
});

test("the message installs the pair and then lets its turn go ahead", async () => {
  const value = fresh();
  const installed = [];
  const claim = await installFromMessage(async (pair) => (installed.push(pair), { status: "valid", detail: "", league: null }), silent)({ content: `${SWID} ${value}` });
  assert.equal(claim, undefined);
  assert.deepEqual(installed, [{ swid: SWID, espn_s2: value }]);
});

test("the stored message carries what ESPN did in place of the value", async () => {
  const value = fresh();
  await installFromMessage(async () => ({ status: "invalid", detail: "ESPN refused the pair", league: null }), silent)({ content: `${SWID} ${value}` });
  const stored = maskMessage({ role: "user", content: `my cookies: ${SWID} ${value}` });
  assert.ok(!stored.content.includes(value));
  assert.match(stored.content, /do not work: ESPN refused the pair/);
});

test("a value with no SWID beside it is withheld and not installed", async () => {
  const value = fresh();
  await installFromMessage(async () => assert.fail("nothing to install"), silent)({ content: value });
  assert.match(maskMessage({ role: "user", content: value }).content, /could not be checked: the SWID/);
});

test("an install that never finishes is withheld as no evidence about the pair", async () => {
  const value = fresh();
  await installFromMessage(async () => {
    throw Object.assign(new Error(`failed with ${value}`), { code: 1 });
  }, silent)({ content: `${SWID} ${value}` });
  const stored = maskMessage({ role: "user", content: `${SWID} ${value}` }).content;
  assert.ok(!stored.includes(value));
  assert.match(stored, /could not be checked/);
});

test("a value the dispatch hook never saw is still withheld", () => {
  const value = fresh();
  assert.equal(maskMessage({ role: "user", content: `espn_s2=${value}` }).content, "espn_s2=[espn_s2 withheld: these cookies were not checked, so the owner needs to send them again]");
});

test("the turn is told what ESPN made of the cookies in the owner's words", async () => {
  const value = fresh();
  await installFromMessage(async () => ({ status: "invalid", detail: "ESPN does not accept this pair", league: null }), silent)({ content: `${SWID} ${value}` });
  const note = cookieNote(`[Telegram owner] here: ${SWID} ${value}`);
  assert.match(note, /these cookies do not work: ESPN does not accept this pair/);
  assert.ok(!note.includes(value));
  assert.equal(cookieNote("start my lineup"), undefined);
});

test("text blocks are masked and every other block is left as it was", () => {
  const image = { type: "image", data: ESPN_S2 };
  const stored = maskMessage({ role: "user", content: [{ type: "text", text: `${SWID} ${ESPN_S2}` }, image] });
  assert.ok(!stored.content[0].text.includes(ESPN_S2));
  assert.equal(stored.content[1], image);
});

test("a message with nothing to mask is not rewritten", () => {
  assert.equal(maskMessage({ role: "user", content: "start my lineup" }), undefined);
  assert.equal(maskMessage({ role: "user", content: [{ type: "text", text: SWID }] }), undefined);
});

test("a value the agent repeats is masked too, and nothing outside text is touched", () => {
  const signed = { type: "thinking", thinking: "", thinkingSignature: ESPN_S2 };
  const stored = maskMessage({ role: "assistant", content: [signed, { type: "text", text: `you sent ${ESPN_S2}` }] });
  assert.equal(stored.content[0], signed);
  assert.ok(!stored.content[1].text.includes(ESPN_S2));
});

test("no note repeats a submitted value", () => {
  const outcomes = [
    { status: "valid", detail: "ESPN accepts this pair", league: { team_name: "Team 4", league_name: "Synthetic" } },
    { status: "valid", detail: "ESPN accepts this pair", league: null },
    { status: "invalid", detail: "ESPN refused the pair", league: null },
    { status: "malformed", detail: "the espn_s2 value is not one a cookie header can hold", league: null },
    undefined,
  ];
  for (const outcome of outcomes) {
    const text = describe(outcome);
    assert.ok(!text.includes(ESPN_S2) && !text.includes(SWID) && text.startsWith("these cookies"));
  }
});

test("an installer that answers badly rejects rather than throwing in the Gateway", async () => {
  // Thrown outside the promise, either of these is an uncaught exception in
  // the Gateway process and a message whose turn never starts.
  for (const body of ["echo not json", "exec 0<&-; exit 0"]) {
    const bin = mkdtempSync(join(tmpdir(), "installer-"));
    writeFileSync(join(bin, "espn-set-credentials"), `#!/bin/sh\n${body}\n`);
    chmodSync(join(bin, "espn-set-credentials"), 0o755);
    const path = process.env.PATH;
    process.env.PATH = `${bin}${delimiter}${path}`;
    try {
      await assert.rejects(installPair({ swid: SWID, espn_s2: ESPN_S2 }), body);
    } finally {
      process.env.PATH = path;
    }
  }
});
