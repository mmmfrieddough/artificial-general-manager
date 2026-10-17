// A cookie stored in a transcript is a working ESPN login for anyone who later
// reads the agent's database.
import assert from "node:assert/strict";
import { chmodSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import test from "node:test";

import { cookiesCommand, installPair, maskMessage, parsePair, replyFor } from "../openclaw/plugin/cookies.mjs";

const SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}";
const ESPN_S2 = `AEb${"Qx7Lm2%2B".repeat(36)}%3D`;
const DECODED = ESPN_S2.replaceAll("%2B", "+").replaceAll("%3D", "=");

const silent = { warn() {} };

test("a pair in the owner's message is stored masked", () => {
  for (const content of [`/espn_cookies ${SWID} ${ESPN_S2}`, `[Telegram owner] /espn_cookies ${ESPN_S2} ${SWID}`, `here they are: ${SWID} ${ESPN_S2}`, `espn_s2=${DECODED}`]) {
    const stored = JSON.stringify(maskMessage({ role: "user", content }));
    assert.ok(!stored.includes(ESPN_S2.slice(10, 60)) && !stored.includes(DECODED.slice(10, 60)), content.slice(0, 30));
  }
});

test("the command's arguments are masked in every spelling the release dispatches", () => {
  for (const command of ["/espn_cookies", "/espn-cookies", "/ESPN_Cookies", "/ espn_cookies", "/espn_cookies@TestBot"]) {
    for (const separator of [" ", "\n"]) {
      const stored = maskMessage({ role: "user", content: `${command}${separator}{short}${separator}not-a-cookie` });
      assert.ok(!stored.content.includes("{short}") && !stored.content.includes("not-a-cookie"), JSON.stringify(command + separator));
    }
  }
});

test("text blocks are masked and every other block is left as it was", () => {
  const image = { type: "image", data: ESPN_S2 };
  const stored = maskMessage({ role: "user", content: [{ type: "text", text: `/espn_cookies ${SWID} ${ESPN_S2}` }, image] });
  assert.ok(!stored.content[0].text.includes(ESPN_S2));
  assert.equal(stored.content[1], image);
});

test("a message with nothing to mask is not rewritten", () => {
  assert.equal(maskMessage({ role: "user", content: "/espn_cookies" }), undefined);
  assert.equal(maskMessage({ role: "user", content: [{ type: "text", text: "start my lineup" }] }), undefined);
});

test("only the owner's messages are touched", () => {
  for (const role of ["assistant", "toolResult"]) {
    assert.equal(maskMessage({ role, content: [{ type: "text", text: ESPN_S2 }] }), undefined);
  }
});

test("the pair is read in either order and must be exactly two values", () => {
  assert.deepEqual(parsePair(` ${SWID}\n${ESPN_S2} `), { swid: SWID, espn_s2: ESPN_S2 });
  assert.deepEqual(parsePair(`${ESPN_S2} ${SWID}`), { swid: SWID, espn_s2: ESPN_S2 });
  assert.equal(parsePair(ESPN_S2), undefined);
  assert.equal(parsePair(`${SWID} ${ESPN_S2} extra`), undefined);
});

test("the command installs the pair and never repeats it", async () => {
  const outcomes = [
    { status: "valid", detail: "ESPN accepted the pair", league: { team_name: "Team 4", league_name: "Synthetic" } },
    { status: "valid", detail: "ESPN accepted the pair", league: null },
    { status: "invalid", detail: "ESPN refused the pair", league: null },
    { status: "upstream_unavailable", detail: "ESPN did not answer", league: null },
    { status: "malformed", detail: "the espn_s2 value is not one a cookie header can hold", league: null },
  ];
  for (const outcome of outcomes) {
    const installed = [];
    const command = cookiesCommand(async (pair) => (installed.push(pair), outcome), silent);
    const { text } = await command.handler({ args: `${SWID} ${ESPN_S2}` });
    assert.deepEqual(installed, [{ swid: SWID, espn_s2: ESPN_S2 }]);
    assert.ok(!text.includes(ESPN_S2) && !text.includes(SWID), outcome.status);
  }
});

test("a bare or badly formed command says what to send and installs nothing", async () => {
  const command = cookiesCommand(async () => assert.fail("nothing to install"), silent);
  for (const args of [undefined, "", ESPN_S2, `${SWID} ${ESPN_S2} extra`]) {
    assert.match((await command.handler({ args })).text, /\/espn_cookies <SWID> <espn_s2>/);
  }
});

test("an install that never answers changes nothing and says so", async () => {
  const command = cookiesCommand(async () => {
    throw Object.assign(new Error(`failed with ${ESPN_S2}`), { code: 1 });
  }, silent);
  const { text } = await command.handler({ args: `${SWID} ${ESPN_S2}` });
  assert.match(text, /nothing changed/);
  assert.ok(!text.includes(ESPN_S2));
});

test("a reply always says whether anything changed", () => {
  assert.match(replyFor({ status: "invalid", detail: "x", league: null }), /nothing changed/);
  assert.match(replyFor({ status: "unknown", detail: "x", league: null }), /nothing changed/);
  assert.doesNotMatch(replyFor({ status: "valid", detail: "x", league: null }), /nothing changed/);
});

test("an installer that answers badly rejects rather than throwing in the Gateway", async () => {
  // Thrown outside the promise, either of these is an uncaught exception in
  // the Gateway process and a command that never replies.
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
