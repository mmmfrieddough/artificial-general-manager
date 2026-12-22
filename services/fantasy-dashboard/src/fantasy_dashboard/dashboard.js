const all = location.pathname === "/sources";
document.querySelector(`nav a[href="${location.pathname}"]`).setAttribute("aria-current", "page");
if (all) {
  document.title = "Sources · AGM";
  document.querySelector("h1").textContent = "Recorded sources";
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
  weather: "Weather",
};
const date = new Intl.DateTimeFormat(undefined, {
  month: "short", day: "numeric", year: "numeric",
});
const time = new Intl.DateTimeFormat(undefined, {
  hour: "numeric", minute: "2-digit", timeZoneName: "short",
});
const summary = document.querySelector("#summary");

function show(sources) {
  if (!sources.length) {
    summary.textContent = "No history yet. Run just agent in this checkout, then refresh after the recorder’s first poll.";
    return;
  }
  const rows = all ? sources : sources
    .filter(s => s.last_read !== null)
    .sort((a, b) => b.last_read - a.last_read)
    .slice(0, 3);
  summary.textContent = all
    ? "Each source the recorder has checked in this checkout."
    : rows.length ? "Most recently recorded in this checkout." : "Waiting for the first successful read.";
  for (const {source, last_read} of rows) {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const value = document.createElement("dd");
    term.textContent = names[source] ?? source;
    if (last_read === null) {
      value.textContent = "No reads yet";
    } else {
      const instant = new Date(last_read * 1000);
      const clock = document.createElement("time");
      clock.dateTime = instant.toISOString();
      clock.textContent = time.format(instant);
      value.append(date.format(instant), " ", clock);
    }
    row.append(term, value);
    document.querySelector("dl").append(row);
  }
  document.querySelector("section a").hidden = rows.length === sources.length;
  document.querySelector("section").hidden = rows.length === 0;
}

try {
  const response = await fetch("/api/sources");
  if (!response.ok) throw new Error(response.status);
  show(await response.json());
} catch {
  summary.textContent = "Couldn’t read this checkout’s history. Refresh to try again.";
}
