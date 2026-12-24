import {matchupDials} from "/needle.js";

const page = location.pathname === "/" ? "/matchup" : location.pathname;
const title = {"/matchup": "Matchup", "/season": "Season odds", "/sources": "Recorded sources"}[page];
document.title = title + " · AGM";
document.querySelector("h1").textContent = title;
document.querySelector(`nav a[href="${page}"]`).setAttribute("aria-current", "page");

const preview = document.documentElement.hasAttribute("data-preview");
if (preview) {
  document.querySelector("header span").textContent = "Local preview";
  document.querySelector("footer").textContent = "Development installation · Read only";
}

const names = {
  template: "ESPN projections",
  league: "League",
  matchups: "Matchups",
  simulation: "ESPN season simulation",
  plays: "Play-by-play",
  injury_report: "NFL injury report",
  injury_listings: "ESPN injury listings",
  inactives: "Game-day inactives",
  headlines: "NFL headlines",
  nfl_transactions: "NFL transactions",
  weather: "Weather",
};
const date = new Intl.DateTimeFormat(undefined, {
  month: "short", day: "numeric", year: "numeric",
});
const time = new Intl.DateTimeFormat(undefined, {
  hour: "numeric", minute: "2-digit", timeZoneName: "short",
});
const summary = document.querySelector("#summary");
const content = document.querySelector("#content");
const stopped = document.querySelector("#stopped");

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Writing the same text again could have a screen reader repeat it.
function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function card(heading) {
  const panel = element("section");
  panel.append(element("h2", heading));
  content.append(panel);
  return panel;
}

function timestamp(seconds) {
  const instant = new Date(seconds * 1000);
  const clock = element("time", time.format(instant));
  clock.dateTime = instant.toISOString();
  return [date.format(instant), " ", clock];
}

function showSources(sources) {
  summary.textContent = "Each source the recorder has checked in this checkout.";
  const list = element("dl");
  for (const {source, last_read} of sources) {
    const row = element("div");
    const value = element("dd");
    if (last_read === null) value.textContent = "No reads yet";
    else value.append(...timestamp(last_read));
    row.append(element("dt", names[source] ?? source), value);
    list.append(row);
  }
  card("Last successful read").append(list);
}

function age(seconds) {
  const minutes = Math.floor((Date.now() / 1000 - seconds) / 60);
  if (minutes < 1) return "just now";
  if (minutes < 60) return minutes + " min ago";
  if (minutes < 1440) return Math.floor(minutes / 60) + " hr ago";
  const days = Math.floor(minutes / 1440);
  return days === 1 ? "1 day ago" : days + " days ago";
}

function note(label, seconds, warning) {
  const line = element("p", label, warning ? "warning" : "note");
  if (seconds != null) {
    const since = element("span", age(seconds));
    since.dataset.since = seconds;
    line.append(" · ", since, " · ", ...timestamp(seconds));
  }
  content.append(line);
}

function poll(data, key, label, late) {
  const source = data.polls?.[key];
  if (source?.read != null) note(label, source.read, late);
  if (source?.failed != null) note(names[key] + " · Latest poll failed", source.failed, true);
}

function showForecast({forecast, no_forecast: reason}) {
  if (!forecast) return note(reason ? "No AGM forecast: " + reason : "The AGM forecast isn’t ready yet.");
  note(`AGM forecast · ${forecast.runs.toLocaleString()} simulations · Model ${forecast.version}`, forecast.at);
  for (const [game, held] of Object.entries(forecast.held)) {
    note(`${game} is simulated from an earlier moment: ${held}.`, null, true);
  }
  if (forecast.uncovered.length) note("Not simulated: " + forecast.uncovered.join(", "));
}

function showMatchup(data) {
  const weeks = data.weeks ?? [];
  const period = weeks.length > 1 ? "Weeks " + weeks.join(" & ")
    : weeks.length ? "Week " + weeks[0] : "Period " + data.period;
  setText(summary, !data.matchups ? "No matchup recorded yet."
    : data.matchups.length ? period : period + " · No matchup scheduled for this team.");
  for (const game of data.matchups ?? []) {
    const panel = card(game.bracket ?? "Regular season");
    const sides = [game.home, game.away].filter(Boolean);
    const winner = game[game.decision?.toLowerCase()];
    const mine = sides.find(side => side.mine);
    const other = sides.find(side => !side.mine);
    if (game.forecast) {
      const dials = element("div", null, "dials");
      dials.append(...matchupDials(mine, other, game.forecast));
      panel.append(dials);
    }
    for (const side of sides) {
      const row = element("div", null, "team");
      const name = element("div", side.name);
      if (side.mine) name.append(element("span", "You"));
      const points = element("strong", side.points.toFixed(2));
      if (!game.decision && side.projected != null) {
        points.append(element("small", "Proj. " + side.projected.toFixed(2)));
      }
      row.append(name, points);
      panel.append(row);
    }
    if (!game.away) panel.append(element("p", "No opponent this period"));
    else if (winner) panel.append(element("p", winner.name + " won"));
    else if (game.decision === "TIE") panel.append(element("p", "Tie"));
    else showForecast(game);
  }
  poll(data, "matchups", data.late ? "Scores and projections are out of date" : "ESPN scores and projections", data.late);
}

const percent = new Intl.NumberFormat(undefined, {style: "percent", maximumFractionDigits: 1});

function showSeason(data) {
  const {model, espn} = data;
  summary.textContent = data.name || "Season " + data.season;
  if (model || espn) {
    const panel = card("Season outcomes");
    for (const [key, label] of [["title", "Win the title"], ["playoffs", "Make the playoffs"], ["bye", "Earn a first-round bye"]]) {
      panel.append(element("h3", label));
      for (const [source, odds] of [["AGM", model], ["ESPN", espn]]) {
        if (!odds) continue;
        const row = element("div", source, "odds " + source.toLowerCase());
        const bar = element("progress");
        bar.value = odds[key];
        bar.setAttribute("aria-label", source + " · " + label);
        row.append(bar, element("b", percent.format(odds[key])));
        panel.append(row);
      }
    }
  }
  if (model) {
    note(`AGM · ${model.runs.toLocaleString()} simulations · Model ${model.version}`, model.at);
    if (model.at < data.polls?.league.read) {
      note("The latest saved AGM run predates the latest league read.", null, true);
    }
  } else {
    note(data.model_error ? "Couldn’t read the saved AGM odds." : "No AGM odds saved yet.", null, data.model_error);
  }
  note(espn ? "ESPN simulation" : "No ESPN simulation recorded yet.", espn?.at);
  poll(data, "simulation", "ESPN simulation checked");
}

function launchData() {
  const launch = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData");
  if (launch !== null) {
    history.replaceState(null, "", location.pathname);
    // If this launch fails, a refresh must not reuse the previous credentials.
    sessionStorage.removeItem("agm.launch");
    return launch;
  }
  return sessionStorage.getItem("agm.launch");
}

const live = page === "/matchup";
const launch = preview ? null : launchData();
let shown, answered;

function fail(text) {
  if (shown) setText(stopped, `Updates stopped at ${time.format(answered)}. ${text}`);
  else setText(summary, text);
}

function show(data) {
  content.replaceChildren();
  if (page === "/sources" ? !data.length : !data.season) {
    summary.textContent = "No history yet. " + (preview ? "Run just agent in this checkout. " : "")
      + (live ? "This page fills in" : "Refresh") + " after the recorder’s first poll.";
    return;
  }
  if (page === "/sources") return showSources(data);
  document.querySelector("#league").textContent = [data.league, data.season].filter(Boolean).join(" · ");
  if (live) showMatchup(data);
  else showSeason(data);
  if (data.history_error) note("Couldn’t read the recorded history.", null, true);
  else if (!data.polls) note("Waiting for the first recorder poll.");
  poll(data, "league", "ESPN league");
  const next = document.querySelector("#next");
  next.href = live ? "/season" : "/matchup";
  next.textContent = live ? "View season odds →" : "View matchup →";
}

// Returns whether the launch was accepted.
async function load(signal) {
  const response = await fetch("/api" + page, {
    headers: launch ? {Authorization: "tma " + launch} : {},
    redirect: "error",
    signal,
  });
  if (response.status === 401) {
    sessionStorage.removeItem("agm.launch");
    fail("Open the dashboard from your bot’s private chat in Telegram.");
    return false;
  }
  if (!response.ok) throw new Error(response.status);
  const body = await response.text();
  if (body === shown) return true;
  if (launch) sessionStorage.setItem("agm.launch", launch);
  show(JSON.parse(body));
  shown = body;
  return true;
}

const PAUSE = 1000;
const PATIENCE = 10_000;
let visit;

// Each call replaces `visit`, which ends any earlier call's loop.
async function refresh() {
  const current = visit = {};
  let waiting = Date.now();
  while (current === visit) {
    try {
      if (!await load(AbortSignal.timeout(PATIENCE))) return;
      waiting = answered = Date.now();
      setText(stopped, "");
    } catch {
      if (current !== visit) return;
      if (!shown || Date.now() - waiting >= PATIENCE) fail("Couldn’t load the dashboard. Trying again…");
    }
    await new Promise(done => setTimeout(done, PAUSE));
  }
}

function follow() {
  visit = undefined;
  if (!document.hidden) refresh();
}

// A restored page can otherwise show old data without checking the launch again.
window.addEventListener("pageshow", event => {
  if (event.persisted) location.reload();
});

// An unchanged or missing answer redraws nothing, so ages advance here.
setInterval(() => {
  for (const node of content.querySelectorAll("[data-since]")) setText(node, age(node.dataset.since));
}, 1000);

if (live) {
  document.addEventListener("visibilitychange", follow);
  follow();
} else {
  load().catch(() => {
    fail("Couldn’t load the dashboard. Refresh to try again.");
  });
}
