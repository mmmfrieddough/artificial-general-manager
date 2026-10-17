// A message carrying the owner's ESPN cookies installs them before its turn is
// dispatched, and the transcript write hook replaces them with what ESPN made of
// them. The turn then goes on as usual, reading the stored message, so the
// agent carries on with setup and never sees a value.

import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { promisify } from "node:util";

const run = promisify(execFile);

// Only a backstop for an installer that hangs. Its ESPN retries and backoff can
// run past a minute against a slow ESPN, and that answer is worth waiting for.
const INSTALL_TIMEOUT_MS = 300_000;

// `espn_s2` is a few hundred characters of URL-encoded base64 opening with
// `AE`, and a cookie inspector may show it decoded. Anything shorter is not a
// cookie ESPN accepts.
const ESPN_S2 = /(?<![A-Za-z0-9%+/])AE[A-Za-z0-9%+/=]{100,}/g;

const SWID = /\{[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}/;

// The dispatch hook and the write hook run on different loads of this module,
// so what one learns reaches the other through the process. Keyed by a digest,
// so no value is held after its install.
const OUTCOMES = Symbol.for("agm-context.cookie-outcomes");
const outcomes = (globalThis[OUTCOMES] ??= new Map());

const digest = (value) => createHash("sha256").update(value).digest("hex");

export function findPair(text) {
  const espn_s2 = text.match(ESPN_S2)?.[0];
  if (!espn_s2) return undefined;
  return { swid: text.match(SWID)?.[0], espn_s2 };
}

// What the agent reads in place of the value, so a later turn replaying the
// message is told the same thing.
export function placeholder(outcome) {
  if (!outcome) return "[espn_s2 withheld: these cookies were not checked, so they were not saved]";
  const { status, detail, league } = outcome;
  if (status === "valid" && league) {
    return `[espn_s2 withheld: these cookies work and are saved, connecting ${league.team_name} in ${league.league_name}]`;
  }
  if (status === "valid") return "[espn_s2 withheld: these cookies work and are saved; no league is bound yet]";
  if (status === "invalid") return `[espn_s2 withheld: these cookies do not work, so they were not saved: ${detail}]`;
  return `[espn_s2 withheld: these cookies could not be checked, so they were not saved: ${detail}]`;
}

function maskText(text) {
  return text.replace(ESPN_S2, (value) => placeholder(outcomes.get(digest(value))));
}

// Only the owner's messages: the model never sees a value this masks, so no
// later message can carry one, and the rest hold provider signatures that a
// base64 match would corrupt.
export function maskMessage(message) {
  if (message?.role !== "user") return undefined;
  const { content } = message;
  if (typeof content === "string") {
    const masked = maskText(content);
    return masked === content ? undefined : { ...message, content: masked };
  }
  if (!Array.isArray(content)) return undefined;
  const blocks = content.map((block) => {
    if (block?.type !== "text" || typeof block.text !== "string") return block;
    const text = maskText(block.text);
    return text === block.text ? block : { ...block, text };
  });
  return blocks.some((block, i) => block !== content[i]) ? { ...message, content: blocks } : undefined;
}

// The pair goes over standard input, since arguments are visible to every
// process on the host. What comes back is a status naming neither value.
export async function installPair(pair) {
  const running = run("espn-set-credentials", { timeout: INSTALL_TIMEOUT_MS });
  // An installer that exits before reading its input fails this write, and its
  // exit or its output settles the promise either way.
  running.child.stdin.on("error", () => {});
  running.child.stdin.end(JSON.stringify(pair));
  return JSON.parse((await running).stdout);
}

// Never claims the message: the turn it starts is how setup carries on.
export function installFromMessage(install, logger) {
  return async (event) => {
    const pair = findPair(event.content ?? "");
    if (!pair) return;
    let outcome;
    if (!pair.swid) {
      outcome = { status: "malformed", detail: "no SWID, wrapped in braces, came with it", league: null };
    } else {
      try {
        outcome = await install(pair);
      } catch (error) {
        // The error is the installer's exit, never its input, but its output
        // is not repeated anywhere in case a value reached it.
        logger.warn(`agm-context: the cookie install did not finish (${error.code ?? error.signal ?? "no code"})`);
        outcome = { status: "unknown", detail: "the installer did not finish, so this is no evidence about the pair", league: null };
      }
    }
    outcomes.set(digest(pair.espn_s2), outcome);
  };
}
