// How a page reaches the dashboard's data, signed with the Telegram launch.

export const preview = document.documentElement.hasAttribute("data-preview");
const PATIENCE = 10_000;

function launchData() {
  const launch = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData");
  if (launch !== null) {
    history.replaceState(null, "", location.pathname + location.search);
    // If this launch fails, a refresh must not reuse the previous credentials.
    sessionStorage.removeItem("agm.launch");
    return launch;
  }
  return sessionStorage.getItem("agm.launch");
}

const launch = preview ? null : launchData();

// A restored page can otherwise show old data without checking the launch again.
window.addEventListener("pageshow", event => {
  if (event.persisted) location.reload();
});

export class Refused extends Error {}

export async function ask(path, signal) {
  const response = await fetch("/api" + path, {
    headers: launch ? {Authorization: "tma " + launch} : {},
    redirect: "error",
    signal,
  });
  if (response.status === 401) {
    sessionStorage.removeItem("agm.launch");
    throw new Refused("Open the dashboard from your bot’s private chat in Telegram.");
  }
  if (!response.ok) throw new Error(response.status);
  if (launch) sessionStorage.setItem("agm.launch", launch);
  return response;
}

// Follows a stream while the page is visible, and asks again when it breaks. `opened`
// is called at each new connection. `take` gets its first body and each that differs
// from the last. `heard` gets null while all is well, and otherwise what is wrong and
// when the stream last answered, in ms.
export function follow(path, {take, opened, heard}) {
  let visit, answered;

  async function refresh() {
    const connection = visit = new AbortController();
    let shown;
    const timeout = () => setTimeout(() => connection.abort(), PATIENCE);
    let timer = timeout();
    try {
      const response = await ask(path, connection.signal);
      opened();
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let pending = "";
      while (true) {
        const {value, done} = await reader.read();
        if (visit !== connection) return;
        if (done) throw new Error("Stream ended");
        // Each event has one JSON line or a heartbeat comment. A network
        // chunk may split an event or contain several superseded snapshots.
        const events = (pending + value).split("\n\n");
        pending = events.pop();
        if (!events.length) continue;
        const latest = events.findLast(event => event.startsWith("data: "))?.slice(6);
        if (latest && latest !== shown) {
          take(JSON.parse(latest));
          shown = latest;
        }
        answered = Date.now();
        heard(null);
        clearTimeout(timer);
        timer = timeout();
      }
    } catch (error) {
      if (visit !== connection) return;
      if (error instanceof Refused) return heard(error.message, answered);
      if (!answered || Date.now() - answered >= PATIENCE) heard("Couldn’t load the dashboard. Trying again…", answered);
      setTimeout(() => {
        if (visit === connection) refresh();
      }, 1000);
    } finally {
      clearTimeout(timer);
      connection.abort();
    }
  }

  function turn() {
    visit?.abort();
    visit = undefined;
    if (!document.hidden) refresh();
  }
  document.addEventListener("visibilitychange", turn);
  turn();
}
