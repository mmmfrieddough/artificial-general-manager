// The owner's ESPN cookies arrive in a chat command the Gateway answers itself,
// so no model turn runs on them, and a transcript write hook keeps them out of
// every stored copy of the conversation, including the command's own message.

import { execFile } from "node:child_process";
import { promisify } from "node:util";

const COMMAND = "espn_cookies";

const run = promisify(execFile);

// Only a backstop for an installer that hangs. Its ESPN retries and backoff can
// run past a minute against a slow ESPN, and that answer is worth waiting for.
const INSTALL_TIMEOUT_MS = 300_000;

const WITHHELD = `[withheld: cookies go through /${COMMAND}]`;

// `espn_s2` is a few hundred characters of URL-encoded base64 opening with
// `AE`, and a cookie inspector may show it decoded.
const ESPN_S2 = /(?<![A-Za-z0-9%+/])AE[A-Za-z0-9%+/=]{100,}/g;

// Everything after the command, in every spelling the release dispatches:
// a space after the slash, either case, a hyphen for the underscore, and the
// pair on lines of its own. Inbound text can carry an envelope ahead of the
// command, so it is not anchored.
const COMMAND_ARGUMENTS = /(\/\s*espn[_-]cookies(?:@\w+)?)\s+\S[\s\S]*/gi;

const USAGE = [
  `Send both cookies in one message: /${COMMAND} <SWID> <espn_s2>`,
  "SWID keeps its braces. Neither value is repeated back or kept in the conversation.",
  "/owner_setup explains where to find them.",
].join("\n");

function maskText(text) {
  return text.replace(COMMAND_ARGUMENTS, `$1 ${WITHHELD}`).replace(ESPN_S2, WITHHELD);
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

export function parsePair(args) {
  const values = args.split(/\s+/).filter(Boolean);
  if (values.length !== 2) return undefined;
  const [first, second] = values;
  return second.startsWith("{") && !first.startsWith("{")
    ? { swid: second, espn_s2: first }
    : { swid: first, espn_s2: second };
}

export function replyFor(outcome) {
  const { status, detail, league } = outcome;
  if (status === "valid" && league) {
    return `ESPN accepted the cookies. They now connect ${league.team_name} in ${league.league_name}.`;
  }
  if (status === "valid") {
    return "ESPN accepted the cookies and they are installed. Send /owner_setup to choose your league.";
  }
  if (status === "malformed") {
    return `Those are not two cookie values, so nothing changed: ${detail}.\n\n${USAGE}`;
  }
  if (status === "invalid") {
    return `ESPN refused these cookies, so nothing changed: ${detail}.`;
  }
  return `ESPN gave no clear answer, so nothing changed: ${detail}. The cookies may well be fine; try again in a while.`;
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

export function cookiesCommand(install, logger) {
  return {
    name: COMMAND,
    description: "Hand over ESPN's SWID and espn_s2 cookies without the conversation keeping them.",
    acceptsArgs: true,
    handler: async (ctx) => {
      const pair = parsePair(ctx.args ?? "");
      if (!pair) return { text: USAGE };
      try {
        return { text: replyFor(await install(pair)) };
      } catch (error) {
        // The error is the installer's exit, never its input, but its output
        // is not repeated anywhere in case a value reached it.
        logger.warn(`agm-context: the cookie install did not finish (${error.code ?? error.signal ?? "no code"})`);
        if (error.code === "ENOENT") {
          return { text: "This installation has no cookie installer, so nothing changed. Redeploying it from the current release installs one." };
        }
        return { text: "The cookies could not be checked just now, so nothing changed. Try again in a while." };
      }
    },
  };
}
