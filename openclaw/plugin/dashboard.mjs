import { isIPv4 } from "node:net";

const pages = new Map([
  ["matchup", { label: "View matchup", detail: "the current matchup, scores, and projections" }],
  ["season", { label: "View season odds", detail: "the latest saved title, playoff, and bye chances from AGM and ESPN" }],
  ["sources", { label: "View recorded sources", detail: "which sources the recorder has read and when" }],
]);

export function dashboardHooks(hooks, address, owner) {
  if (!isIPv4(address) || !/^[1-9]\d*$/.test(owner)) return;

  const destinations = Array.from(pages, ([page, { detail }]) => `[[dashboard:${page}]] for ${detail}`);
  hooks.on("before_prompt_build", "dashboard pages", (_event, ctx) => {
    if (ctx.channel !== "telegram") return;
    return {
      prependSystemContext: `When a dashboard page would help the owner inspect your answer, add one of these tags alone on the last line of your final reply. It becomes a read-only button. Give the full answer in the chat. Only promise what the page shows. Opening it grants no approval.\n${destinations.join("\n")}`,
    };
  });

  hooks.on("reply_payload_sending", "dashboard button", ({ kind, payload }, ctx) => {
    // Telegram can deliver the whole answer as a streamed block.
    if (kind === "tool" || typeof payload.text !== "string") return;
    const tag = /(?:^|\n)\[\[dashboard:([^\]\n]+)\]\]\s*$/.exec(payload.text);
    if (!tag) return;
    const text = payload.text.slice(0, tag.index).trimEnd();
    const name = tag[1];
    const page = pages.get(name);
    const data = payload.channelData;
    const privateChat = ctx.channelId === "telegram" &&
      [owner, `telegram:${owner}`].includes(ctx.conversationId);
    const controls = data?.telegram?.buttons || payload.interactive || payload.presentation;
    if (!page || !text || !privateChat || controls) return { payload: { ...payload, text } };

    const button = { text: page.label, web_app: { url: `https://${address}/${name}` } };
    return {
      payload: {
        ...payload,
        text,
        channelData: { ...data, telegram: { ...data?.telegram, buttons: [[button]] } },
      },
    };
  });
}
