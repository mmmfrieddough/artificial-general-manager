// A message carrying the owner's ESPN cookies installs them before its turn is
// dispatched. The turn is told what ESPN made of them, and every transcript
// write replaces the value with the same note, so the stored conversation never
// holds a cookie. The turn itself may still be sent the owner's words as typed.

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

// The hooks run on different loads of this module, so what the dispatch hook
// learns reaches the others through the process. Keyed by a digest, so no
// value is held after its install.
const OUTCOMES = Symbol.for("agm-context.cookie-outcomes");
const outcomes = (globalThis[OUTCOMES] ??= new Map());

const digest = (value) => createHash("sha256").update(value).digest("hex");

export function findPair(text) {
  const espn_s2 = text.match(ESPN_S2)?.[0];
  if (!espn_s2) return undefined;
  return { swid: text.match(SWID)?.[0], espn_s2 };
}

export function describe(outcome) {
  if (!outcome) return "these cookies were not checked, so the owner needs to send them again";
  const { status, detail, league } = outcome;
  if (status === "valid" && league) return `these cookies work, and they connect ${league.team_name} in ${league.league_name}`;
  if (status === "valid") return "these cookies work; no league is chosen yet";
  if (status === "invalid") return `these cookies do not work: ${detail}`;
  return `these cookies could not be checked: ${detail}`;
}

// What the turn is told, wherever the owner's words reach it from.
export function cookieNote(prompt) {
  const value = prompt.match(ESPN_S2)?.at(-1);
  if (!value) return undefined;
  return `The ESPN cookies in the owner's message were checked before this turn: ${describe(outcomes.get(digest(value)))}.`;
}

function maskText(text) {
  return text.replace(ESPN_S2, (value) => `[espn_s2 withheld: ${describe(outcomes.get(digest(value)))}]`);
}

// Text only, in every role: the agent may have seen the value and repeated it,
// and provider signatures live outside text blocks, where a long base64 match
// would corrupt them.
export function maskMessage(message) {
  const content = message?.content;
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
      outcome = { status: "malformed", detail: "the SWID, with its braces, was not in the same message", league: null };
    } else {
      try {
        outcome = await install(pair);
      } catch (error) {
        // The error is the installer's exit, never its input, but its output
        // is not repeated anywhere in case a value reached it.
        logger.warn(`agm-context: the cookie install did not finish (${error.code ?? error.signal ?? "no code"})`);
        outcome = { status: "unknown", detail: "the check did not finish, which says nothing about the cookies", league: null };
      }
    }
    outcomes.set(digest(pair.espn_s2), outcome);
  };
}
