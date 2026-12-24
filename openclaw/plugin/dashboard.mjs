import { readFileSync } from "node:fs";
import { isIPv4 } from "node:net";
import { join } from "node:path";

const pages = [
  { path: "matchup", name: "Matchup", detail: "every matchup in the league this week, the owner's first, with live scores, ESPN's projections, and AGM's own win chance and margin from its live simulation with the score, clock, and last play it counts in each game, which can differ from what your win chance tool gives" },
  { path: "season", name: "Season odds", detail: "the latest saved title, playoff, and bye chances from AGM and ESPN" },
  { path: "sources", name: "Recorded sources", detail: "which sources the recorder has read and when" },
];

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
    const matches = pages.filter(({ name }) => new RegExp(`\\b${name} page\\b`, "i").test(last));
    if (matches.length === 1) pending = { text, sessionKey, page: matches[0] };
  });

  hooks.on("message_sent", "dashboard button", async ({ success, messageId, content, sessionKey }, ctx) => {
    if (ctx.channelId !== "telegram" || !ownerIds.includes(ctx.conversationId)) return;
    if (!pending || pending.sessionKey !== sessionKey || pending.text !== content.trim()) return;
    const { path, name } = pending.page;
    pending = undefined;
    if (!success || !/^[1-9]\d*$/.test(messageId)) return;

    const button = { text: `View ${name.toLowerCase()}`, web_app: { url: `https://${address}/${path}` } };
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
