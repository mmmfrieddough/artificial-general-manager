const page = location.pathname === "/" ? "/matchup" : location.pathname;
const title = {"/matchup": "Matchup", "/season": "Season odds", "/sources": "Recorded sources"}[page];
document.title = title + " · AGM";
document.querySelector("h1").textContent = title;
document.querySelector(`nav a[href="${page}"]`).setAttribute("aria-current", "page");

const names = {
  template: "ESPN projections",
  league: "League",
  matchups: "Matchups",
  simulation: "ESPN season simulation",
  plays: "Play-by-play",
  injury_report: "NFL injury report",
  injury_listings: "ESPN injury listings",
  inactives: "Game-day inactives",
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
  if (seconds != null) line.append(" · ", age(seconds), " · ", ...timestamp(seconds));
  content.append(line);
}

function poll(data, key, label) {
  const source = data.polls?.[key];
  if (source?.read != null) note(label, source.read);
  if (source?.failed != null) note(names[key] + " · Latest poll failed", source.failed, true);
}

function showMatchup(data) {
  const weeks = data.weeks ?? [];
  const period = weeks.length > 1 ? "Weeks " + weeks.join(" & ")
    : weeks.length ? "Week " + weeks[0] : "Period " + data.period;
  summary.textContent = !data.matchups ? "No matchup recorded yet."
    : data.matchups.length ? period : period + " · No matchup scheduled for this team.";
  for (const game of data.matchups ?? []) {
    const panel = card(game.bracket ?? "Regular season");
    const sides = [game.home, game.away].filter(Boolean);
    const winner = game[game.decision?.toLowerCase()];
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
  }
  poll(data, "matchups", "ESPN scores and projections");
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

async function load() {
  const sources = page === "/sources";
  const response = await fetch(sources ? "/api/sources" : "/api/snapshot");
  if (!response.ok) throw new Error(response.status);
  const data = await response.json();
  if (sources ? !data.length : !data.season) {
    summary.textContent = "No history yet. Run just agent in this checkout, then refresh after the recorder’s first poll.";
    return;
  }
  if (sources) return showSources(data);
  document.querySelector("#league").textContent = [data.league, data.season].filter(Boolean).join(" · ");
  const season = page === "/season";
  if (season) showSeason(data);
  else showMatchup(data);
  if (data.history_error) note("Couldn’t read the recorded history.", null, true);
  else if (!data.polls) note("Waiting for the first recorder poll.");
  poll(data, "league", "ESPN league");
  const next = document.querySelector("#next");
  next.href = season ? "/matchup" : "/season";
  next.textContent = season ? "View matchup →" : "View season odds →";
}

load().catch(() => {
  summary.textContent = "Couldn’t read this checkout’s history. Refresh to try again.";
});
