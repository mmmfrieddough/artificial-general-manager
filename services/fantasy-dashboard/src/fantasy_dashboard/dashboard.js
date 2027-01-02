import {Refused, ask, preview} from "/connection.js";

import {navigate, notice, requested, weeks} from "/navigation.js";
import {destination, changeWeek} from "/routes.mjs";

const page = location.pathname;
const title = {"/season": "Season odds", "/sources": "Recorded sources"}[page];
document.title = title + " · AGM";
document.querySelector("h1").textContent = title;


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

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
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

function poll(data, key, label) {
  const source = data.polls?.[key];
  if (source?.read != null) note(label, source.read);
  if (source?.failed != null) note(names[key] + " · Latest poll failed", source.failed, true);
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

function show(data) {
  content.replaceChildren();
  if (page === "/sources" ? !data.length : !data.season) {
    summary.textContent = "No history yet. " + (preview ? "Run just agent in this checkout. " : "")
      + "Refresh after the recorder’s first poll.";
    return;
  }
  if (page === "/sources") return showSources(data);
  document.querySelector("#league").textContent = [data.league, data.season].filter(Boolean).join(" · ");
  showSeason(data);
  if (data.history_error) note("Couldn’t read the recorded history.", null, true);
  else if (!data.polls) note("Waiting for the first recorder poll.");
  poll(data, "league", "ESPN league");
  const next = document.querySelector("#next");
  const selector = document.querySelector("#team");
  if (data.teams?.length) {
    selector.hidden = false;
    selector.replaceChildren(...data.teams.map(({name,team}) => new Option(name, team)));
    selector.value = data.team;
    selector.onchange = () => location.assign(destination("season", changeWeek({season: data.season, team: selector.value}, requested.week)));
  }
  next.href = document.querySelector("#navigation a").href;
  next.textContent = "View matchup →";
}

setInterval(() => {
  for (const node of content.querySelectorAll("[data-since]")) node.textContent = age(node.dataset.since);
}, 60_000);

async function load() {
  const schedule = weeks().catch(() => null);
  if (page === "/sources") return show(await (await ask(page)).json());
  const {team, season} = requested;
  let data;
  try {
    data = await (await ask(page + (team ? "?team=" + team : ""))).json();
  } catch (error) {
    if (error.message !== "404") throw error;
  }
  if (!data || season && season != data.season) {
    notice("That team or season is unavailable. Showing the default team.");
    data = await (await ask(page)).json();
    navigate({}, "replaceState");
  }
  const index = await schedule;
  if (requested.week && index && !index.weeks?.some(one => one.week == requested.week)) {
    notice("That week is unavailable. Showing the current week.");
    delete requested.week;
    navigate(data.team ? {team: data.team} : {}, "replaceState");
  }
  show(data);
}

load().catch(error => {
  summary.textContent = error instanceof Refused ? error.message
    : "Couldn’t load the dashboard. Refresh to try again.";
});
