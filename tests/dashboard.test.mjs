import assert from "node:assert/strict";
import { join } from "node:path";
import test from "node:test";

import { dashboardHooks } from "../openclaw/plugin/dashboard.mjs";

function register(address = "192.0.2.1", owner = "42") {
  const handlers = {};
  const hooks = { on(hook, _name, handler) { handlers[hook] = handler; } };
  dashboardHooks(hooks, join(import.meta.dirname, ".."), address, owner);
  return handlers;
}

const { reply_payload_sending: send } = register();
const chat = { channelId: "telegram", conversationId: "telegram:42" };
const answer = "You lead by 14 points.";
const reply = (page) => ({ kind: "final", payload: { text: answer + "\n\n[[dashboard:" + page + "]]" } });

test("only an installation with a Telegram owner and dashboard offers page buttons", () => {
  for (const address of ["", "127.0.0.1:8000", "https://example.org", "1.2.3.4/other"]) {
    assert.deepEqual(register(address), {});
  }
  assert.deepEqual(register("192.0.2.1", ""), {});
  const build = register().before_prompt_build;
  assert.equal(build({}, { channel: "webchat" }), undefined);
  assert.ok(build({}, { channel: "telegram" }).prependSystemContext);
});

test("each known destination produces exactly one native Mini App button on the same reply", () => {
  for (const page of ["season", "matchup", "sources"]) {
    const event = reply(page);
    event.payload.replyToId = "3";
    event.payload.channelData = { telegram: { silent: true }, other: {} };
    const { payload } = send(event, { ...chat, conversationId: "42" });
    assert.equal(payload.text, answer);
    assert.equal(payload.replyToId, "3");
    const [[button]] = payload.channelData.telegram.buttons;
    assert.ok(button.text);
    assert.deepEqual(payload.channelData, {
      telegram: { silent: true, buttons: [[{
        text: button.text, web_app: { url: "https://192.0.2.1/" + page },
      }]] },
      other: {},
    });
  }
});

test("a reply can neither choose a different address nor attach controls outside the owner's chat", () => {
  for (const page of ["unknown", "../other", "season?team=2", "https://example.org", "__proto__"]) {
    assert.deepEqual(send(reply(page), chat).payload, { text: answer });
  }
  for (const ctx of [{}, { ...chat, channelId: "webchat" }, { ...chat, conversationId: "17" },
    { ...chat, conversationId: "telegram:-42" }]) {
    assert.deepEqual(send(reply("matchup"), ctx).payload, { text: answer });
  }
});

test("Telegram can deliver the answer as a streamed block with a prefixed chat ID", () => {
  const event = { ...reply("season"), kind: "block" };
  const { payload } = send(event, chat);
  assert.equal(payload.text, answer);
  assert.equal(payload.channelData.telegram.buttons[0][0].web_app.url, "https://192.0.2.1/season");
});

test("ordinary text, tool output, and existing buttons are left alone", () => {
  for (const text of [answer, undefined, "For example [[dashboard:season]]", "[[dashboard:season]]\nMore text."]) {
    assert.equal(send({ kind: "final", payload: { text } }, chat), undefined);
  }
  assert.equal(send({ ...reply("matchup"), kind: "tool" }, chat), undefined);
  const buttons = [[{ text: "Existing", callback_data: "existing" }]];
  for (const controls of [{ channelData: { telegram: { buttons } } }, { interactive: {} }, { presentation: {} }]) {
    const event = reply("season");
    Object.assign(event.payload, controls);
    assert.deepEqual(send(event, chat).payload, { text: answer, ...controls });
  }
});
