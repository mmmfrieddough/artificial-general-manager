// The owner's ESPN cookies arrive in a chat command the Gateway answers itself,
// so no model turn runs on them, and a transcript write hook keeps them out of
// every stored copy of the conversation, including the command's own message.

import { execFile } from "node:child_process";

export const COMMAND = "espn_cookies";

// Above the installer's own ESPN request budget, so a slow ESPN is reported by
// the installer rather than cut off mid-write.
const INSTALL_TIMEOUT_MS = 90_000;

export const WITHHELD = `[withheld: cookies go through /${COMMAND}]`;

// `espn_s2` is a few hundred characters of URL-encoded base64 opening with
// `AE`, and a cookie inspector may show it decoded.
const ESPN_S2 = /(?<![A-Za-z0-9%+/])AE[A-Za-z0-9%+/=]{100,}/g;

// The rest of the command's line, whatever shape the pair arrived in. Inbound
// text can carry an envelope ahead of the command, so it is not anchored.
const COMMAND_LINE = new RegExp(`(/${COMMAND}(?:@\\w+)?)[ \\t]+\\S[^\\n]*`, "g");

const USAGE = [
  `Send both cookies in one message: /${COMMAND} <SWID> <espn_s2>`,
  "SWID keeps its braces. Neither value is repeated back or kept in the conversation.",
].join("\n");

function maskText(text) {
  return text.replace(COMMAND_LINE, `$1 ${WITHHELD}`).replace(ESPN_S2, WITHHELD);
}

// Only the owner's messages: the model never sees a value this masks, so no
// later message can carry one, and the rest hold provider signatures that a
// base64 match would corrupt.
export function maskMessage(message) {
  if (message?.role !== "user") return undefined;
  const { content } = message;
  let masked;
  if (typeof content === "string") {
    masked = maskText(content);
    if (masked === content) return undefined;
  } else if (Array.isArray(content)) {
    let changed = false;
    masked = content.map((block) => {
      if (block?.type !== "text" || typeof block.text !== "string") return block;
      const text = maskText(block.text);
      if (text === block.text) return block;
      changed = true;
      return { ...block, text };
    });
    if (!changed) return undefined;
  } else {
    return undefined;
  }
  return { ...message, content: masked };
}

export function parsePair(args) {
  const values = args.trim().split(/\s+/).filter(Boolean);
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
export function installPair(pair) {
  return new Promise((resolve, reject) => {
    const child = execFile(
      "espn-set-credentials",
      { timeout: INSTALL_TIMEOUT_MS },
      (error, stdout) => (error ? reject(error) : resolve(JSON.parse(stdout))),
    );
    child.stdin.end(JSON.stringify(pair));
  });
}

export function cookiesCommand(install, logger) {
  return {
    name: COMMAND,
    description: "Hand over ESPN's SWID and espn_s2 cookies without the conversation keeping them.",
    acceptsArgs: true,
    requireAuth: true,
    handler: async (ctx) => {
      const pair = parsePair(ctx.args ?? "");
      if (!pair) return { text: USAGE };
      try {
        return { text: replyFor(await install(pair)) };
      } catch (error) {
        // The error is the installer's exit, never its input, but its output
        // is not repeated anywhere in case a value reached it.
        logger.warn(`agm-context: the cookie install did not finish (${error.code ?? error.signal ?? "no code"})`);
        return { text: "The cookies could not be checked just now, so nothing changed. Try again in a while." };
      }
    },
  };
}
