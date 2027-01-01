import {chances, matchupDials} from "/needle.js";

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

// The date goes with it only when it is not today's.
function moment(seconds, timeStyle = "short") {
  const instant = new Date(seconds * 1000);
  const today = instant.toDateString() === new Date().toDateString();
  return instant.toLocaleString(undefined, today ? {timeStyle} : {timeStyle, dateStyle: "medium"});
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

function wait(seconds) {
  const waited = Math.max(0, Math.floor(Date.now() / 1000 - seconds));
  return waited < 60 ? waited + " s" : Math.floor(waited / 60) + " min";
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
  note(`AGM forecast · ${forecast.runs.toLocaleString()} simulations · Model ${forecast.version}`);
  for (const [game, held] of Object.entries(forecast.held)) {
    note(`${game} is simulated from an earlier moment: ${held}.`, null, true);
  }
  if (forecast.uneven?.length) {
    note(`${forecast.uneven.join(", ")}: ESPN’s passing and receiving projections don’t match. Simulated as they are.`, null, true);
  }
  if (forecast.uncovered.length) note("Not simulated: " + forecast.uncovered.join(", "));
}

// The owner goes on the left, and otherwise the home team. The odds and what the
// plays did to them are the left team's.
function seated({home, away, odds, ...game}) {
  const won = game.decision === "HOME" ? home : game.decision === "AWAY" ? away : null;
  if (!away?.mine) return {...game, left: home, right: away, odds, won};
  const flipped = odds && {
    ...odds,
    win_chance: 1 - odds.win_chance,
    margins: odds.margins.map(margin => -margin).reverse(),
  };
  const games = game.games.map(one => ({
    ...one,
    effect: one.effect && -one.effect,
    moved: one.moved && {...one.moved, effect: -one.moved.effect},
  }));
  return {...game, games, left: away, right: home, odds: flipped, won};
}

// How long, in ms, a play that moved the matchup is drawn attention to. The `news`
// animation in dashboard.css runs as long.
const FLASH = 2500;
const BIG = 0.01; // the smallest effect drawn attention to
let watched;

// Notes when each big play was first seen to have moved the matchup on show. One it
// was opened with is not news.
function notice({id, games}) {
  const opened = watched?.id !== id;
  if (opened) watched = {id, seen: new Map()};
  for (const {play, effect} of games) {
    if (Math.abs(effect) >= BIG && !watched.seen.has(play)) {
      watched.seen.set(play, opened ? -Infinity : performance.now());
    }
  }
  return opened;
}

const flashed = play => performance.now() - (watched.seen.get(play) ?? -Infinity);

function flash(node, play) {
  const since = flashed(play);
  if (since >= FLASH) return;
  node.classList.add("news");
  // Each closer estimate draws the page again, and this goes on where it was.
  node.style.animationDelay = -since + "ms";
}

// What a play did to the chance to win, by the team it helped.
function moved({effect, plays}, {left, right}) {
  const line = element("p", null, "effect " + (effect > 0 ? "left" : "right"));
  line.append(
    element("b", `+${(100 * Math.abs(effect)).toFixed(1)} ${(effect > 0 ? left : right).name}`),
    element("small", plays > 1 ? ` chance to win, over ${plays} plays` : " chance to win"),
  );
  return line;
}

// What the odds were run from. A play brings nothing newer from the league, so
// each has its own time, and either can be behind what ESPN shows now.
function counted({polled_at, at}, game) {
  const list = element("div", null, "counted");
  list.append(element("h3", "Counted in these odds"));
  list.append(element("p", "Rosters, projections, and injuries as of " + moment(polled_at)));
  if (game.games.length) list.append(element("p", "Plays through " + moment(at, "medium")));
  for (const one of game.games) {
    const {away, home, score, clock, last_play: play, moved: earlier} = one;
    const row = element("div");
    row.append(element("b", `${away} ${score[1]} at ${home} ${score[0]}`), element("span", clock), element("p", play));
    if (one.effect) {
      const line = moved(one, game);
      flash(line, one.play);
      row.append(line);
    } else if (earlier) {
      const last = element("div", null, "earlier");
      last.append(element("p", `Earlier, ${earlier.clock} · ${earlier.last_play.trim()}`), moved(earlier, game));
      row.append(last);
    }
    list.append(row);
  }
  return list;
}

// Says that plays are missing from the odds, and for how long the first has been.
function lag(behind) {
  if (!behind) return [];
  const line = element("span", behind.plays + (behind.plays === 1 ? " play" : " plays") + " behind · ", "behind");
  const waited = element("span", wait(behind.since));
  waited.dataset.waited = behind.since;
  line.append(waited);
  return [line];
}

const CHOICE = "agm.matchup";

function showPicker(games, chosen, data) {
  const panel = card("This week’s matchups");
  for (const game of games) {
    const row = element("button", null, "matchup");
    row.type = "button";
    row.id = "matchup-" + game.id;
    row.setAttribute("aria-pressed", game === chosen);
    row.append(
      element("span", game.right ? `${game.left.name} vs. ${game.right.name}` : game.left.name),
      element("span", !game.right ? "No opponent" : game.odds ? chances(game.odds).join(" / ") : ""),
    );
    row.addEventListener("click", () => {
      sessionStorage.setItem(CHOICE, game.id);
      show(data);
    });
    panel.append(row);
  }
}

function showMatchup(data) {
  const weeks = data.weeks ?? [];
  const period = weeks.length > 1 ? "Weeks " + weeks.join(" & ")
    : weeks.length ? "Week " + weeks[0] : "Period " + data.period;
  const games = (data.matchups ?? []).map(seated);
  setText(summary, !data.matchups ? "No matchup recorded yet."
    : games.length ? period : period + " · No matchups scheduled.");
  const game = games.find(one => String(one.id) === sessionStorage.getItem(CHOICE))
    ?? games.find(one => one.left.mine) ?? games[0];
  if (game) {
    const {left, right, odds, decision} = game;
    const panel = card(game.bracket ?? "Regular season");
    if (odds) {
      const opened = notice(game);
      const quiet = !opened && !game.games.some(one => flashed(one.play) < FLASH);
      const dials = element("div", null, "dials");
      dials.append(...matchupDials(left, right, odds, {behind: lag(game.behind), quiet}));
      panel.append(dials);
      panel.append(counted(data.forecast, game));
    }
    if (game.no_odds) panel.append(element("p", "No odds: " + game.no_odds, "warning"));
    for (const side of [left, right].filter(Boolean)) {
      const row = element("div", null, "team");
      const name = element("div", side.name);
      if (side.mine) name.append(element("span", "You"));
      const points = element("strong", side.points.toFixed(2));
      if (!decision && side.projected != null) {
        points.append(element("small", "Proj. " + side.projected.toFixed(2)));
      }
      row.append(name, points);
      panel.append(row);
    }
    if (!right) panel.append(element("p", "No opponent this period"));
    else if (game.won) panel.append(element("p", game.won.name + " won"));
    else if (decision === "TIE") panel.append(element("p", "Tie"));
    if (games.length > 1) showPicker(games, game, data);
    if (games.some(one => one.right && !one.decision)) showForecast(data);
  }
  poll(data, "matchups", data.late ? "ESPN scores are out of date" : "ESPN scores", data.late);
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
  // A row being chosen is drawn again, and should keep the keyboard's place.
  const focused = document.activeElement?.id;
  draw(data);
  if (focused) document.getElementById(focused)?.focus({preventScroll: true});
}

function draw(data) {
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

function apply(body) {
  if (body === shown) return;
  if (launch) sessionStorage.setItem("agm.launch", launch);
  show(JSON.parse(body));
  shown = body;
}

async function load(signal) {
  const response = await fetch("/api" + page + (live ? "/stream" : ""), {
    headers: launch ? {Authorization: "tma " + launch} : {},
    redirect: "error",
    signal,
  });
  if (signal?.aborted) return;
  if (response.status === 401) {
    sessionStorage.removeItem("agm.launch");
    fail("Open the dashboard from your bot’s private chat in Telegram.");
    return;
  }
  if (!response.ok) throw new Error(response.status);
  if (!live) apply(await response.text());
  return response;
}

const PATIENCE = 10_000;
let visit;

async function refresh() {
  const connection = visit = new AbortController();
  const timeout = () => setTimeout(() => connection.abort(), PATIENCE);
  let timer = timeout();
  try {
    const response = await load(connection.signal);
    if (!response) return;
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
      const latest = events.findLast(event => event.startsWith("data: "));
      if (latest) apply(latest.slice(6));
      answered = Date.now();
      setText(stopped, "");
      clearTimeout(timer);
      timer = timeout();
    }
  } catch {
    if (visit !== connection) return;
    if (!shown || Date.now() - answered >= PATIENCE) fail("Couldn’t load the dashboard. Trying again…");
    setTimeout(() => {
      if (visit === connection) refresh();
    }, 1000);
  } finally {
    clearTimeout(timer);
    connection.abort();
  }
}

function follow() {
  visit?.abort();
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
  for (const node of content.querySelectorAll("[data-waited]")) setText(node, wait(node.dataset.waited));
}, 1000);

if (live) {
  document.addEventListener("visibilitychange", follow);
  follow();
} else {
  load().catch(() => {
    fail("Couldn’t load the dashboard. Refresh to try again.");
  });
}
