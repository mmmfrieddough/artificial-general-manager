import { readFileSync } from "node:fs";
import { isIPv4 } from "node:net";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const pages = [
  { path: "matchup", name: "Matchup", detail: "current matchups with live scores, win chances, and margins, or recorded results, lineups, and plays where available. Live odds can differ from your win chance tool" },
  { path: "season", name: "Season odds", detail: "the latest saved title, playoff, and bye chances from AGM and ESPN" },
  { path: "sources", name: "Recorded sources", detail: "which sources the recorder has read and when" },
];

function selection(line) {
  line = line.replaceAll("**", "");
  const matches = pages.flatMap(page => {
    const pattern = new RegExp(`\\b${page.name} page\\b`, "gi");
    return Array.from(line.matchAll(pattern), match => ({page, rest: line.slice(match.index + match[0].length).trim()}));
  });
  if (matches.length !== 1) return;
  const [{page, rest}] = matches;
  const target = {};
  if (rest.startsWith("(")) {
    const fields = /^\(([^()]+)\)[.!]?$/.exec(rest);
    if (!fields) return;
    for (const field of fields[1].toLowerCase().split(",")) {
      const parts = /^([a-z]+)\s+(\S+)$/.exec(field.trim());
      if (!parts || parts[1] in target) return;
      target[parts[1]] = parts[2];
    }
  }
  return { ...page, target };
}

export function dashboardHooks(hooks, repository, address, owner) {
  if (!isIPv4(address) || !/^[1-9]\d*$/.test(owner)) return;

  const ownerIds = [owner, `telegram:${owner}`];
  const destinations = pages.map(({ name, detail }) => `"${name} page" for ${detail}`);
  hooks.on("before_prompt_build", "dashboard pages", (_event, ctx) => {
    if (ctx.channel !== "telegram") return;
    const instructions = readFileSync(join(repository, "knowledge", "dashboard.md"), "utf8").trim();
    return { prependSystemContext: [instructions, ...destinations].join("\n") };
  });

  // Registering either outbound rewrite hook disables Telegram progress for
  // every reply. The delivery event omits existing keyboards, so we rely on
  // the agent's final text being sent separately from interactive prompts.
  let pending;
  hooks.on("before_agent_finalize", "dashboard selection", ({ lastAssistantMessage, sessionKey }, ctx) => {
    if (ctx.channel !== "telegram" || !ownerIds.includes(ctx.chatId)) return;
    pending = undefined;
    // OpenClaw strips reply directives before reporting Telegram delivery.
    const text = lastAssistantMessage?.trim().replace(/^\[\[\s*reply_to(?:_current|\s*:\s*\d+)\s*\]\]\s*/i, "");
    if (!text || !sessionKey) return;
    const last = text.split("\n").at(-1);
    const page = selection(last);
    if (page) pending = { text, sessionKey, page };
  });

  hooks.on("message_sent", "dashboard button", async ({ success, messageId, content, sessionKey }, ctx) => {
    if (ctx.channelId !== "telegram" || !ownerIds.includes(ctx.conversationId)) return;
    if (!pending || pending.sessionKey !== sessionKey || pending.text !== content.trim()) return;
    const { path, name, target } = pending.page;
    pending = undefined;
    if (!success || !/^[1-9]\d*$/.test(messageId)) return;

    // The Gateway can load a copy of the plugin without its sibling services.
    const routes = join(repository, "services/fantasy-dashboard/src/fantasy_dashboard/routes.mjs");
    const { destination } = await import(pathToFileURL(routes).href);
    const link = destination(path, target);
    if (!link) return;
    const button = { text: `View ${name.toLowerCase()}`, web_app: { url: `https://${address}${link}` } };
    const url = `https://api.telegram.org/bot${process.env.TELEGRAM_BOT_TOKEN}/editMessageReplyMarkup`;
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: owner, message_id: Number(messageId), reply_markup: { inline_keyboard: [[button]] } }),
        signal: AbortSignal.timeout(5000),
        redirect: "error",
      });
      if (response.ok && (await response.json()).ok) return;
    } catch {
      // Fetch errors can include the bot token in the request URL.
    }
    throw new Error("Telegram did not attach the dashboard button");
  });
}
