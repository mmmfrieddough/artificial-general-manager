import assert from "node:assert/strict";
import { join } from "node:path";
import test from "node:test";

import { dashboardHooks } from "../openclaw/plugin/dashboard.mjs";
import plugin from "../openclaw/plugin/index.mjs";

function register(address = "192.0.2.1", owner = "42") {
  const handlers = {};
  const hooks = { on(hook, _name, handler) { handlers[hook] = handler; } };
  dashboardHooks(hooks, join(import.meta.dirname, ".."), address, owner);
  return handlers;
}

const chat = { channelId: "telegram", conversationId: "telegram:42" };
const agent = { channel: "telegram", chatId: "42" };
const answer = "You lead by 14 points.\nThe Matchup page shows both lineups.";
const final = (lastAssistantMessage) => ({ sessionKey: "main", lastAssistantMessage });
const sent = { success: true, messageId: "17", sessionKey: "main", content: answer };

test("only an installation with a Telegram owner and dashboard offers page buttons", () => {
  for (const address of ["", "127.0.0.1:8000", "https://example.org", "1.2.3.4/other"]) {
    assert.deepEqual(register(address), {});
  }
  assert.deepEqual(register("192.0.2.1", ""), {});
  const build = register().before_prompt_build;
  assert.equal(build({}, { channel: "webchat" }), undefined);
  assert.ok(build({}, agent).prependSystemContext);
});

test("a configured plugin registers neither hook that disables Telegram previews", () => {
  const env = process.env;
  const hooks = new Set();
  try {
    process.env = { ...env, AGM_DASHBOARD_IPV4: "192.0.2.1", AGM_OWNER_TELEGRAM_ID: "42" };
    plugin.register({
      rootDir: ".",
      on(event) { hooks.add(event); },
      registerService() {},
      registerTool() {},
    });
  } finally {
    process.env = env;
  }
  assert.ok(hooks.has("message_sent"));
  assert.equal(hooks.has("reply_payload_sending"), false);
  assert.equal(hooks.has("message_sending"), false);
});

test("a closing page name adds one Mini App button to the delivered answer", async (t) => {
  const hooks = register();
  for (const [name, path, prefix] of [
    ["Matchup", "matchup", ""],
    ["Season odds", "season", "[[reply_to_current]] "],
    ["Recorded sources", "sources", "[[reply_to:12]]\n"],
  ]) {
    const content = `Open the ${name} page for details.`;
    const edit = t.mock.method(globalThis, "fetch", async () => Response.json({ ok: true }));
    hooks.before_agent_finalize(final(prefix + content + "\n"), agent);
    await hooks.message_sent({ ...sent, content }, chat);
    await hooks.message_sent({ ...sent, content }, chat);
    assert.equal(edit.mock.callCount(), 1);
    const [url, request] = edit.mock.calls[0].arguments;
    assert.ok(url.endsWith("/editMessageReplyMarkup"));
    assert.deepEqual(JSON.parse(request.body), {
      chat_id: "42",
      message_id: 17,
      reply_markup: { inline_keyboard: [[{
        text: `View ${name.toLowerCase()}`, web_app: { url: "https://192.0.2.1/" + path },
      }]] },
    });
    edit.mock.restore();
  }
});

test("tool output, other chats, and interactive prompts do not receive the answer's keyboard", async (t) => {
  const edit = t.mock.method(globalThis, "fetch", async () => Response.json({ ok: true }));
  const hooks = register();
  await hooks.message_sent(sent, chat);
  hooks.before_agent_finalize(final(answer), agent);
  for (const ctx of [{}, { ...chat, channelId: "webchat" }, { ...chat, conversationId: "17" },
    { ...chat, conversationId: "telegram:-42" }]) {
    await hooks.message_sent(sent, ctx);
  }
  await hooks.message_sent({ ...sent, sessionKey: "other" }, chat);
  await hooks.message_sent({ ...sent, content: "Approve opening the Matchup page?" }, chat);
  assert.equal(edit.mock.callCount(), 0);
  await hooks.message_sent(sent, { ...chat, conversationId: "42" });
  assert.equal(edit.mock.callCount(), 1);
});

test("a failed send or a new answer without one supported page clears the selection", async (t) => {
  const hooks = register();
  const edit = t.mock.method(globalThis, "fetch", async () => Response.json({ ok: true }));
  for (const content of ["Ordinary answer", "View the Other page.", "Matchup page\nMore text.",
    "The Matchup page and the Season odds page.", "https://example.org/season"]) {
    hooks.before_agent_finalize(final(answer), agent);
    hooks.before_agent_finalize(final(content), agent);
    await hooks.message_sent({ ...sent, content }, chat);
    await hooks.message_sent(sent, chat);
  }
  for (const event of [{ ...sent, success: false }, { ...sent, messageId: undefined }]) {
    hooks.before_agent_finalize(final(answer), agent);
    await hooks.message_sent(event, chat);
    await hooks.message_sent(sent, chat);
  }
  assert.equal(edit.mock.callCount(), 0);
});

test("a failed keyboard edit reports no bot URL and never resends the answer", async (t) => {
  const hooks = register();
  const edit = t.mock.method(globalThis, "fetch", async (url) => { throw new Error(url); });
  hooks.before_agent_finalize(final(answer), agent);
  await assert.rejects(hooks.message_sent(sent, chat), { message: "Telegram did not attach the dashboard button" });
  assert.equal(edit.mock.callCount(), 1);
});

test("specific buttons use the same destinations the dashboard can restore", async (t) => {
  const hooks = register();
  const edit = t.mock.method(globalThis, "fetch", async () => Response.json({ ok: true }));
  for (const [target, path] of [
    ["Matchup page (week 14, team 2)", "/matchup?week=14&team=2"],
    ["**Matchup page** (season 2026, week 16, matchup 77)", "/matchup?season=2026&week=16&matchup=77"],
    ["Matchup page (season 2026, week 14, matchup all)", "/matchup?season=2026&week=14&matchup=all"],
    ["Matchup page (week 14, team 2, play 1001)", "/matchup?week=14&team=2&play=1001"],
    ["Matchup page (team 1, game 102)", "/matchup?team=1&game=102"],
    ["Matchup page (team 1, player -16002)", "/matchup?team=1&player=-16002"],
    ["Matchup page (matchup 41, tab Players)", "/matchup?matchup=41&tab=players"],
    ["Season odds page (team 3)", "/season?team=3"],
  ]) {
    const content = "See the " + target + ".";
    hooks.before_agent_finalize(final(content), agent);
    await hooks.message_sent({ ...sent, content }, chat);
    const [, request] = edit.mock.calls.at(-1).arguments;
    const button = JSON.parse(request.body).reply_markup.inline_keyboard[0][0];
    assert.equal(button.web_app.url, "https://192.0.2.1" + path);
  }
});

test("a malformed destination never degrades into an unrelated button", async (t) => {
  const hooks = register();
  const edit = t.mock.method(globalThis, "fetch", async () => Response.json({ ok: true }));
  for (const target of [
    "Matchup page (week 0)", "Matchup page (team 1, team 2)",
    "Matchup page (week 14", "Matchup page (week 14) (team 2)",
    "Matchup page (matchup all, game 7)", "Matchup page (player 4, tab plays)",
    "Matchup page (host 123)", "Matchup page (week 14&team=3)",
    "Recorded sources page (team 3)", "Season odds page (league 2)",
  ]) {
    hooks.before_agent_finalize(final(target), agent);
    await hooks.message_sent({ ...sent, content: target }, chat);
  }
  assert.equal(edit.mock.callCount(), 0);
});
