// The week's matchups as their games are played: the odds, what moved them, and every
// game and player behind them. Everything of a matchup is from its left team's side.

import {changeWeek, destination, focusTeam} from "/routes.mjs";
import {navigate, notice, requested, weeks} from "/navigation.js";
import {Refused, ask, follow, preview} from "/connection.js";
import {Graph, before, escaped, spark, weekday} from "/graph.js";
import {ChanceDial, MarginDial, flattened} from "/needle.js";

const BIG = 0.01; // the smallest effect that counts as a big play
const FLASH = 2500; // ms a big play is marked when it arrives, as long as the `news` animation in matchup.css
const SPANS = [["1 h", 3600], ["15 min", 900]];
const PAGE = 30; // plays listed at a time
const NIGHT = 8 * 3600; // seconds, longer than between two games of one day
const SLOTS = ["QB", "RB", "RB/WR", "WR", "WR/TE", "TE", "FLEX", "OP", "D/ST", "K"];
const ORDINALS = ["", "1st", "2nd", "3rd", "4th"];
const SIDES = ["left", "right"];
const CHOICE = "agm.matchup";
const OPEN = "agm.margin";
const LOST = "Earlier odds and plays couldn’t be loaded. Trying again…";

const $ = id => document.getElementById(id);
const page = document.querySelector(".page");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const roomy = matchMedia("(min-width: 1060px), (min-width: 680px) and (min-height: 800px)"); // for both dials

let data; // the newest view
let troubled = null; // what is wrong with the connection
let lost = false; // whether the week so far could not be loaded
let chances = []; // [time, the home team's chance by home team]
let original = {}; // both totals projected before the week's first kickoff, by home team
let kickoff = 0; // when that is
const plays = new Map(); // by ESPN's id, in the order they were counted
const arrived = new Map(); // when each big play first showed up while the page was open

let choice = sessionStorage.getItem(CHOICE); // a matchup's id, or "all"
let tab = "games";
let onlyGame = 0;
let bigOnly = true;
let biggest = false; // whether the list goes by how far each play moved the odds
let week = false; // whether the graph covers the week or the latest day
let picked = 0;
let listed = PAGE;
let about = false;
let order = []; // the games in progress, held still while they are watched

class Markup {
  constructor(text) {
    this.text = text;
  }
}

// Markup with everything put into it escaped, unless it is markup itself.
function html(strings, ...values) {
  const plain = value => value instanceof Markup ? value.text
    : Array.isArray(value) ? value.map(plain).join("")
    : value === false || value == null ? ""
    : escaped(value);
  return new Markup(String.raw({raw: strings}, ...values.map(plain)));
}

const written = new WeakMap();

// Draws only what changed, and keeps the keyboard's place. The page's policy allows no
// style attributes, so a size is given as `data-style`.
function write(node, {text}) {
  if (written.get(node) === text) return;
  written.set(node, text);
  const buttons = [...node.querySelectorAll("button")];
  const focused = buttons.indexOf(document.activeElement);
  node.innerHTML = text;
  for (const styled of node.querySelectorAll("[data-style]")) styled.style.cssText = styled.dataset.style;
  if (focused >= 0) node.querySelectorAll("button")[focused]?.focus({preventScroll: true});
}

const time = (at, options) => new Date(1000 * at).toLocaleTimeString(undefined, {hour: "numeric", minute: "2-digit", ...options});
const date = at => new Date(1000 * at).toDateString();
const now = () => Date.now() / 1000;
const signed = value => value == null ? "N/A" : (value < 0 ? "−" : "") + Math.abs(value).toFixed(1);
const plural = (count, one) => `${count} ${one}${count === 1 ? "" : "s"}`;

// Today's time, or another day's with its name.
const moment = (at, options) => (date(at) === date(now()) ? "" : weekday(at) + " ") + time(at, options);

function ago(at) {
  const seconds = Math.max(0, Math.round(now() - at));
  if (seconds < 60) return `${seconds}\u00a0s\u00a0ago`;
  return seconds < 3600 ? `${Math.floor(seconds / 60)}\u00a0min\u00a0ago` : moment(at);
}

const defense = name => name.endsWith("D/ST");
const plainName = name => name.replace(/ (Jr\.|Sr\.|I{2,3}|IV|V)$/, "");
const lastName = name => defense(name) ? name : plainName(name).split(" ").slice(1).join(" ") || name;
const initialed = name => defense(name) ? name : `${name[0]}. ${lastName(name)}`;

// Matchup odds and play effects are recorded from the home team’s side.
function seated(game) {
  const {home, away, odds, decision} = game;
  const teams = [home, away];
  const games = new Map(data.games.map(one => [one.id, one]));
  const first = original[home.team];
  const sides = teams.map((team, n) => team && {
    ...team,
    original: first?.[n],
    over: team.lineup.length > 0 && team.lineup.every(({game: id}) => !games.has(id) || games.get(id).over),
  });
  const starters = new Map(sides.flatMap((side, n) => (side?.lineup ?? []).map(one => [one.id, {...one, side: SIDES[n]}])));
  return {
    ...game,
    key: String(home.team),
    sides,
    starters,
    settled: !!decision || sides.every(side => side?.over),
    winner: decision === "HOME" ? home : decision === "AWAY" ? away : null,
    chance: odds?.win_chance,
    margins: odds?.margins,
    margin: odds && sides[0].projected - sides[1].projected,
  };
}

const matchups = () => data.matchups.map(seated);
const chosen = all => all.find(one => String(one.id) === choice) ?? all.find(one => one.sides.some(side => side?.mine)) ?? all[0];
const leader = (value, {sides}) => value >= 0 ? {...sides[0], side: "left"} : {...sides[1], side: "right"};
const startersIn = (id, {starters}) => [...starters.values()].filter(one => one.game === id);

// What a play did to a matchup. It is `clear` where that can be told from nothing, and
// `told` where the number is worth giving.
function effectOf(play, {key}) {
  const [found, clear] = play.found[key] ?? [];
  if (found === undefined) return null;
  return {effect: found, clear, told: key in play.effects, side: found > 0 ? "left" : "right"};
}

const told = (play, matchup) => {
  const found = effectOf(play, matchup);
  return found?.told ? found : null;
};
const big = (play, matchup) => {
  const found = told(play, matchup);
  return found && Math.abs(found.effect) >= BIG ? found : null;
};

const line = ({key}) => chances.filter(([, all]) => key in all)
  .map(([at, all]) => [at, all[key]]);

const points = found => "+" + (100 * Math.abs(found.effect)).toFixed(1);

function mark(found, {sides}) {
  const team = sides[SIDES.indexOf(found.side)];
  return html`<b class="effect ${found.clear ? found.side : "unclear"}">${points(found)} <em>${team.short}</em></b>`;
}

// The play's own words, with each side's starters in its color.
function worded(play, {starters}) {
  let text = html`${play.said}`.text;
  for (const id of play.who) {
    const found = starters.get(id);
    if (!found) continue;
    const last = html`${lastName(found.name)}`.text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    text = text.replace(new RegExp(`[A-Z][\\w'’-]*\\.\\s?${last}`), name => `<b class="${found.side}">${name}</b>`);
  }
  return new Markup(text);
}

// Whose expected points the play changed the most, which is why it moved the odds.
function reasons(play, {starters}, most) {
  const changed = Object.entries(play.changes)
    .map(([id, by]) => ({...starters.get(Number(id)), by}))
    .filter(one => one.side)
    .sort((a, b) => Math.abs(b.by) - Math.abs(a.by));
  return changed.slice(0, most).map((one, n) => html`${n ? ", " : ""}<b class="reason ${one.side}">${lastName(one.name)} ${one.by < 0 ? "−" : "+"}${Math.abs(one.by).toFixed(1)}</b>`);
}

const clubs = id => {
  const game = data.games.find(one => one.id === id);
  return game ? `${game.away}-${game.home}` : "";
};

// Two whole percents that add up to 100, neither certain before it is.
function rounded({chance, settled}) {
  const left = Math.round(100 * chance);
  const shown = settled ? left : Math.max(1, Math.min(99, left));
  return [shown, 100 - shown];
}

function reading({chance, settled}) {
  const best = Math.max(chance, 1 - chance);
  const sure = best > 0.9994 && !settled;
  const [whole, tenth] = (sure ? 99.9 : 100 * best).toFixed(1).split(".");
  return html`${sure && ">"}${whole}<small>.${tenth}%</small>`;
}

// Where something was projected to end before it began.
const tick = (at, most, side = "left") => at != null && html`<s data-style="${side}:${100 * at / most}%"></s>`;

// Both teams' points so far and still expected, one above the other from the same
// edge, so that their lengths compare.
function banked({sides}) {
  if (!sides[1]) return html`<span class="total"><span>${sides[0].name}</span><b>${signed(sides[0].points)}</b></span>`;
  const most = Math.max(1, ...sides.flatMap(side => [side.points, side.projected ?? 0, side.original ?? 0])) / 0.99;
  return html`${sides.map((side, n) => html`<span class="total"><span>${side.name}</span><span><b>${signed(side.points)}</b> <small>${side.over ? "final" : side.projected != null && `of ${side.projected.toFixed(1)} proj.`}</small></span></span>
    <span class="bar ${SIDES[n]}" title="${side.original != null && `Projected ${side.original.toFixed(1)} before the week’s first kickoff`}"><i data-style="width:${100 * side.points / most}%"></i><i data-style="width:${100 * Math.max(0, (side.projected ?? 0) - side.points) / most}%"></i>${tick(side.original, most)}</span>`)}`;
}

function gauge({margin, margins}) {
  const {parts, needle} = flattened(margin, margins);
  return html`<span class="gauge">${parts.map(([side, from, to]) => html`<i class="${side}" data-style="left:${from}%;right:${100 - to}%"></i>`)}<s></s><u class="${margin < 0 ? "right" : "left"}" data-style="left:${needle}%"></u></span>`;
}

// How current the odds are. `short` leaves out how long they have been behind.
function pill(behind, short) {
  const words = !data.archive && !troubled && (data.late || lost || data.polls?.matchups?.failed || data.polls?.league?.failed) ? "Out of date" : data.archive ? (data.week > data.current ? "Scheduled" : "Recorded") : troubled ? "Not updating"
    : behind ? `${behind.plays}${short ? "" : behind.plays === 1 ? " play" : " plays"} behind${short ? "" : ` · ${Math.max(0, Math.floor(now() - behind.since))} s`}`
    : !data.forecast || !data.games.length ? "No odds yet"
    : data.games.some(one => one.live) ? "Live" : "No games on";
  const state = troubled || behind || words === "Out of date" ? "late" : words === "Live" ? "" : "idle";
  return {words: html`<i></i><span>${words}</span>`, state};
}

function setPill(node, behind, short) {
  const {words, state} = pill(behind, short);
  write(node, words);
  node.classList.toggle("late", state === "late");
  node.classList.toggle("idle", state === "idle");
}

const period = () => data.archive ? "Week " + data.week : data.weeks?.length > 1 ? "Weeks " + data.weeks.join(" & ") : data.weeks?.length ? "Week " + data.weeks[0] : "Period " + data.period;

const FOLD = html`<svg class="fold" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4"/></svg>`;
const chanceDial = new ChanceDial(document.querySelector("#chance .face-box"));
const little = new ChanceDial(document.querySelector(".little"));
little.svg.classList.add("plain");
let marginDial, cards = [];

function drawStrip(all, matchup) {
  const row = (side, n, one) => {
    const shown = one.odds ? rounded(one) : null;
    return html`<span class="${SIDES[n]} ${shown && shown[n] >= 50 && "lead"}"><span>${side ? side.short : "Bye"}</span><span>${shown?.[n] ?? (side ? side.points?.toFixed(0) ?? "" : "")}</span></span>`;
  };
  write($("strip"), html`<button type="button" class="whole" data-matchup="all" aria-pressed="${!matchup}">All</button>${all.map(one =>
    html`<button type="button" data-matchup="${one.id}" aria-pressed="${one.id === matchup?.id}">${one.sides.map((side, n) => row(side, n, one))}</button>`)}`);
}

function drawHero(matchup, quick) {
  const {sides, odds, chance, margin, margins, behind} = matchup;
  $("hero").classList.toggle("behind", !!(behind || troubled));
  setPill($("live"), behind);
  $("chance").classList.toggle("bare", !odds);
  const title = $("chance").querySelector("h1");
  const [read, name] = $("chance").querySelectorAll(".read, .name");
  const ahead = odds ? leader(chance - 0.5, matchup) : matchup.winner && leader(matchup.winner.team === sides[0].team ? 1 : -1, matchup);
  title.textContent = odds ? "Chance of winning" : matchup.decision ? "Final" : sides[1] ? data.archive ? period() : "No odds yet" : "No opponent";
  read.className = `read ${ahead?.side ?? ""}`;
  name.className = `name cut ${ahead?.side ?? ""}`;
  write(read, odds ? reading(matchup) : html``);
  name.textContent = odds ? ahead.name : ahead ? ahead.name + " won" : matchup.decision === "TIE" ? "Tie" : "";
  if (odds) {
    chanceDial.show(chance, quick);
    little.show(chance, quick);
    drawMargin(matchup, quick);
  }
  $("margin").hidden = !odds;
  document.querySelector(".little").hidden = !odds;
  const by = odds && leader(margin, matchup);
  write($("mini").children[1], odds
    ? html`<b class="${ahead.side}">${Math.max(...rounded(matchup))}% ${ahead.short}</b> ${by.short} +${Math.abs(margin).toFixed(1)}`
    : html`<b>${sides.filter(Boolean).map(side => `${side.short} ${signed(side.points)}`).join(", ")}</b>`);
  setPill($("mini").children[2], behind, true);
  write($("score"), banked(matchup));
  drawWarnings(matchup);
  $("sheet").hidden = !about;
  $("live").setAttribute("aria-expanded", about);
  if (about) drawAbout(matchup);
}

function drawMargin(matchup, quick) {
  const {margin, margins} = matchup, box = $("margin"), by = leader(margin, matchup);
  const saved = localStorage.getItem(OPEN);
  const opened = saved === null ? roomy.matches : saved === "1";
  const words = `+${Math.abs(margin).toFixed(1)}`;
  if (!opened) {
    marginDial = undefined;
    return write(box, html`<button type="button" class="flat" data-fold aria-expanded="false"><span class="line"><span>Projected margin</span><b class="${by.side}"><span class="full cut">${by.name}</span><span class="short">${by.short}</span>${words}${FOLD}</b></span>${gauge(matchup)}</button>`);
  }
  if (!marginDial) {
    write(box, html`<button type="button" class="turn" data-fold aria-expanded="true"><h2>Projected margin</h2>${FOLD}<span class="face-box"></span><strong></strong><span></span></button>`);
    marginDial = new MarginDial(box.querySelector(".face-box"));
  }
  marginDial.show(margin, margins, quick);
  const [read, name] = box.querySelectorAll(".face-box ~ *");
  read.className = `read ${by.side}`;
  read.textContent = words;
  name.className = `name cut ${by.side}`;
  name.textContent = by.name;
}

function drawWarnings(matchup) {
  const {forecast, no_forecast: reason, polls} = data;
  const lines = [];
  if (data.archive) {
    $("warnings").hidden = false;
    if (data.weeks.length > 1) {
      const scores = matchup.sides.filter(Boolean).map(side => side.short + " " + signed(side.total));
      if (matchup.series) lines.push("Series final · " + scores.join(", "));
      if (data.week !== data.weeks[0]) lines.push("Carry-in · " + matchup.sides.filter(Boolean).map(side => side.short + " " + signed(side.carry)).join(", "));
    }
    if (matchup.final_scores?.length > 1) lines.push("Score corrected " + moment(matchup.final_scores.at(-1).at));
    if (!matchup.starters.size) lines.push("No starting lineup recorded for this week.");
    return write($("warnings"), html`${lines.map(one => html`<p class="warning">${one}</p>`)}`);
  }
  if (matchup.no_odds) lines.push("No odds: " + matchup.no_odds);
  else if (!matchup.decision && matchup.sides[1] && !matchup.odds) {
    lines.push(reason ? "No odds: " + reason : "The odds aren’t ready yet.");
    if (data.games_at) lines.push(`The games are as they stood at ${moment(data.games_at)}.`);
  }
  for (const [game, held] of Object.entries(forecast?.held ?? {})) lines.push(`${game} is simulated from an earlier moment: ${held}.`);
  if (data.late) lines.push("ESPN’s scores are out of date.");
  if (polls?.matchups?.failed) lines.push(`The latest read of ESPN’s scores failed at ${moment(polls.matchups.failed)}.`);
  if (polls?.league?.failed) lines.push(`The latest read of the league failed at ${moment(polls.league.failed)}.`);
  write($("warnings"), html`${lines.map(one => html`<p class="warning">${one}</p>`)}`);
  $("warnings").hidden = !!matchup.odds && !about;
}

// What the odds were run from. A play brings nothing newer from the league, so each
// has its own time, and either can be behind what ESPN shows now.
function drawAbout({bracket}) {
  const {forecast, polls} = data;
  write($("sheet"), html`${(troubled || lost) && html`<p>${troubled || LOST}</p>`}<p>${bracket ?? "Regular season"}</p>${forecast && html`
    <p>Plays counted through <b>${moment(forecast.at, {second: "2-digit"})}</b></p>
    <p>Rosters, projections, and injuries as of <b>${moment(forecast.polled_at)}</b></p>
    <p><b>${forecast.runs.toLocaleString()}</b> simulations of each game</p>
    ${forecast.uneven?.length > 0 && html`<p>ESPN’s passing and receiving projections don’t match, and are simulated as they are: ${forecast.uneven.join(", ")}</p>`}
    ${forecast.uncovered?.length > 0 && html`<p>Left out: ${forecast.uncovered.join(", ")}</p>`}
    <p>Model ${forecast.version}</p>`}
    ${polls?.matchups?.read && html`<p>ESPN’s scores read at <b>${moment(polls.matchups.read)}</b></p>`}`);
}

function latestBig(matchup) {
  return [...plays.values()].findLast(play => big(play, matchup));
}

const fresh = play => play && performance.now() - (arrived.get(play.id) ?? -Infinity) < FLASH;

function drawWhy(matchup) {
  const node = $("why"), play = latestBig(matchup);
  node.hidden = !play;
  if (!play) return;
  const found = effectOf(play, matchup), why = reasons(play, matchup, 2);
  node.className = `why ${found.side}${fresh(play) ? " news" : ""}`;
  write(node, html`${mark(found, matchup)}<span>${worded(play, matchup)}<small>${clubs(play.game)} ${play.played_at} · ${ago(play.at)}</small>${why.length > 0 && html`<small>Expected points: ${why}</small>`}</span>`);
}

const shortClock = ({clock}) => clock === "Halftime" ? "Half" : clock;
const kicksOff = ({kickoff}) => moment(kickoff).replace(/\s*[AP]M$/i, "");

// Where a game stands: the down and how far to go, or what is next.
function situation(game) {
  const {clock, next, ball, down, distance, yardline, home, away} = game;
  if (clock === "Halftime") return html`Halftime`;
  if (/^Q\d 0:00$/.test(clock) && next === "DOWN") return html`Between periods`;
  if (next !== "DOWN") return html`${{TRY: "Extra point next", KICKOFF: "Kickoff next", UNTIMED: "One untimed down"}[next]}`;
  const [has, other] = ball ? [away, home] : [home, away];
  const spot = yardline === 50 ? "midfield" : yardline > 50 ? `${has} ${100 - yardline}` : `${other} ${yardline}`;
  return html`<i class="ball"></i>${has} ${ORDINALS[down]} & ${distance >= yardline ? "goal" : distance} at ${spot}${yardline <= 20 && html`<span class="zone">Red zone</span>`}`;
}

const starter = (one, scored = true) => html`<span class="${one.side}"><b>${lastName(one.name)}</b>${scored && ` ${signed(one.points)}`}</span>`;

function drawGames(matchup, again) {
  const games = data.games.map(one => ({...one, starters: startersIn(one.id, matchup)})).filter(one => one.starters.length);
  const live = games.filter(one => one.live), swing = one => matchup.swings[one.id] ?? 0;
  // The one that can still move the matchup the most comes first. They trade places
  // only when a game starts, or the page is opened again.
  if (again || live.some(one => !order.includes(one.id))) {
    order = live.toSorted((a, b) => swing(b) - swing(a)).map(one => one.id);
  }
  live.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
  const all = [...plays.values()];
  const row = (game, n) => {
    const {away, home, score, clock} = game;
    const own = all.filter(play => play.game === game.id), last = own.at(-1);
    const found = last && told(last, matchup), earlier = !found && own.slice(0, -1).findLast(play => told(play, matchup));
    return html`<button type="button" class="row" data-game="${game.id}">
      <span class="line"><span class="teams">${away} ${score[1]} <em>at</em> ${home} ${score[0]}</span><span class="clock">${!n && live.length > 1 && html`<small>Matters most · </small>`}${shortClock(game)}</span></span>
      <span class="down">${situation(game)}</span><span class="who">${game.starters.map(one => starter(one))}</span>
      ${last && html`<span class="what"><span>${worded(last, matchup)}</span>${found && mark(found, matchup)}</span>`}
      ${earlier && html`<span class="was"><span>${earlier.played_at} · ${worded(earlier, matchup)}</span>${mark(told(earlier, matchup), matchup)}</span>`}</button>`;
  };
  const kicked = (a, b) => (a.kickoff ?? Infinity) - (b.kickoff ?? Infinity);
  const soon = games.filter(one => !one.live && !one.over).sort(kicked), done = games.filter(one => one.over).sort(kicked).reverse();
  write($("games"), html`${live.map(row)}
    ${soon.length > 0 && html`<h2 class="group">Still to come</h2>${soon.map(one => html`<div class="later"><span>${one.kickoff ? kicksOff(one) : ""}</span><span>${one.away} at ${one.home}</span><span class="who">${one.starters.map(man => starter(man, false))}</span></div>`)}`}
    ${done.length > 0 && html`<h2 class="group">Final</h2>${done.map(one => html`<button type="button" class="later" data-game="${one.id}"><span>${one.kickoff ? weekday(one.kickoff) : ""}</span><span>${one.away} ${one.score[1]}, ${one.home} ${one.score[0]}</span><span class="who">${one.starters.map(man => starter(man))}</span></button>`)}`}
    ${!games.length && html`<p class="empty">${data.archive ? "No games recorded for these starters." : "Games show here once the odds are ready."}</p>`}`);
}

const TAGS = {QUESTIONABLE: "Q", DOUBTFUL: "D", OUT: "Out", INJURY_RESERVE: "IR", SUSPENSION: "Susp."};

const toPlay = one => `${Math.round(100 * one.plays)}%`;

// Beside a player's name: that he is out, or how likely he is to play where that is in
// doubt. Nearly everyone has a few chances in a hundred of sitting out.
function doubt(one, {waiting, over}) {
  const tag = TAGS[one.tag], ruled = ["OUT", "INJURY_RESERVE", "SUSPENSION"].includes(one.tag);
  // One hurt since he played was not out for this game.
  if (one.plays === 0) return !(over && one.before) && (ruled ? tag : "Out");
  if (!waiting || one.plays == null || ruled && one.plays <= 0.1) return waiting && tag;
  return (tag || one.plays < 0.95) && [tag, toPlay(one)].filter(Boolean).join(" ");
}

function drawPlayers({sides}) {
  const games = new Map(data.games.map(one => [one.id, one]));
  const slots = new Set([...SLOTS, ...sides.flatMap(side => side?.lineup.map(one => one.slot) ?? [])]);
  const lineups = [[], []];
  for (const slot of slots) {
    const pair = sides.map(side => side?.lineup.filter(one => one.slot === slot) ?? []);
    const count = Math.max(...pair.map(row => row.length));
    for (let n = 0; n < count; n++) pair.forEach((row, i) => lineups[i].push(row[n]));
  }
  const players = lineups.flat().filter(Boolean);
  const most = Math.max(20, ...players.map(one => Math.max(one.points, one.expected ?? 0, one.before ?? 0))) / 0.99;
  const stands = game => !game ? "No game" : game.over ? "Final" : game.live ? shortClock(game) : game.kickoff ? kicksOff(game) : "To play";
  const man = (one, side) => {
    if (!one) return html`<span></span>`;
    const game = games.get(one.game), scored = Math.max(0, one.points), waiting = !game?.live && !game?.over;
    const unsure = doubt(one, {waiting, over: game?.over}), espn = one.projected?.toFixed(1);
    const more = one.plays === 0 && (waiting || !one.before) ? [one.injury]
      : waiting ? [unsure && one.injury, unsure && one.plays != null && `${toPlay(one)} to play`, espn && `ESPN projects ${espn}`]
      : [unsure && one.injury, one.before != null && `Projected ${one.before.toFixed(1)} before the game`, espn && `ESPN projected ${espn}`];
    const tip = more.filter(Boolean).join(" · ");
    return html`<button type="button" data-player="${one.id}" aria-pressed="${player === one.id}" class="man ${side} ${game?.live ? "on" : waiting && "wait"}"><span class="by"><span class="cut">${initialed(one.name)}</span>${unsure && html`<em>${unsure}</em>`}</span><b>${signed(one.points)}</b>
      <span class="bar ${side}"><i data-style="width:${100 * scored / most}%"></i><i data-style="width:${100 * Math.max(0, (one.expected ?? 0) - scored) / most}%"></i>${!waiting && !(one.plays === 0 && !one.before) && tick(one.before, most, side === "left" ? "right" : "left")}</span>
      <small class="stands">${stands(game)}</small><small class="due">${!game?.over && one.expected?.toFixed(1)}</small>
      ${tip && html`<span class="tip">${tip}</span>`}</button>`;
  };
  const left = lineup => {
    const playing = lineup.filter(one => games.get(one.game)?.live).length;
    const waiting = lineup.filter(one => games.has(one.game) && !games.get(one.game).live && !games.get(one.game).over).length;
    return [playing && `${playing} playing`, waiting && `${waiting} to go`].filter(Boolean).join(", ") || "All final";
  };
  const rows = lineups[0].length;
  write($("players"), rows ? html`<div class="heads">${sides.map((side, n) => html`<div class="${SIDES[n]}"><b>${side?.name}</b><small>${side && left(lineups[n].filter(Boolean))}</small></div>`)}</div>
    <div class="key"><span><i></i>Scored</span><span><i class="pale"></i>Still expected</span>${players.some(one => one.before != null && (games.get(one.game)?.live || games.get(one.game)?.over)) && html`<span><s></s>Projected before the game</span>`}</div>
    ${Array.from({length: rows}, (_, n) => html`<div class="pair">${man(lineups[0][n], "left")}<small>${(lineups[0][n] ?? lineups[1][n]).slot}</small>${man(lineups[1][n], "right")}</div>`)}`
    : html`<p class="empty">${data.archive ? "No players recorded." : "Players show here once the odds are ready."}</p>`);
}

// When each day's games began, for the days that have. A night without a kickoff parts
// two days, since midnight can fall between two games of one where the reader is.
function days() {
  const kicked = data.games.map(one => one.kickoff).filter(at => at && at <= now()).sort((a, b) => a - b);
  if (!kicked.length && plays.size) return [Math.min(...[...plays.values()].map(play => play.at))];
  return kicked.filter((at, n) => !n || at - kicked[n - 1] > NIGHT);
}

// The time there is to see: one game, the latest day with games, or the whole week.
function extent() {
  const began = days();
  if (!began.length) return null;
  const all = [...plays.values()], live = data.games.some(one => one.live);
  const newest = Math.max(chances.at(-1)?.[0] ?? 0, began.at(-1));
  if (onlyGame) {
    const game = data.games.find(one => one.id === onlyGame), own = all.filter(play => play.game === onlyGame);
    const from = (game?.kickoff ?? own[0]?.at ?? began[0]) - 60;
    return [from, Math.max(from + 1200, game?.live ? newest : (own.at(-1)?.at ?? from) + 120)];
  }
  const from = began.at(week ? 0 : -1) - 120;
  return [from, Math.max(from + 1800, live ? newest : (all.at(-1)?.at ?? newest) + 300)];
}

// The plays the filters leave, each with the chance once it was counted.
function filtered(matchup, points) {
  return [...plays.values()].filter(play => (!onlyGame || play.game === onlyGame) && startersIn(play.game, matchup).length)
    .map(play => ({...play, ...effectOf(play, matchup), chance: points[before(points, play.at)][1]}))
    .filter(play => !bigOnly || big(play, matchup));
}

const where = play => `${onlyGame ? "" : clubs(play.game) + " "}${play.played_at}`;

const graph = new Graph(
  {plot: document.querySelector(".plot"), map: document.querySelector(".map"), tip: document.querySelector(".tip")},
  {
    tell(at, chance, play) {
      const matchup = chosen(matchups()), ahead = leader(chance - 0.5, matchup);
      const why = play ? reasons(play, matchup, 2) : [];
      return html`${moment(at)} · <b class="${ahead.side}">${Math.round(100 * Math.max(chance, 1 - chance))}% ${ahead.short}</b>${play && html`<br>${mark(play, matchup)} ${worded(play, matchup)}<br><small>${where(play)}${why.length > 0 && " · "}${why}</small>`}`.text;
    },
    pick(play) {
      picked = play.id;
      tab = "plays";
      save();
      draw();
    },
    looked: drawStory,
  },
);

function drawStory() {
  const matchup = chosen(matchups()), range = extent(), points = line(matchup);
  const shown = !!range && points.length > 0 && !!matchup.sides[1];
  $("story").hidden = !shown;
  if (!shown) {
    const known = [...plays.values()].filter(play => startersIn(play.game, matchup).length && (!onlyGame || play.game === onlyGame));
    if (known.length && data.archive) {
      bigOnly = false;
      return drawList(matchup, known);
    }
    return write($("list"), html`<p class="empty">${lost ? LOST : data.archive ? "No plays recorded." : "Plays show here once a game starts."}</p>`);
  }
  const playing = data.games.filter(one => (one.live || one.over) && (week || one.id === onlyGame || one.kickoff >= days().at(-1)))
    .filter(one => startersIn(one.id, matchup).length)
    .sort((a, b) => b.live - a.live || order.indexOf(a.id) - order.indexOf(b.id) || b.kickoff - a.kickoff);
  const chip = (words, id) => html`<button type="button" data-only="${id}" aria-pressed="${id === onlyGame}">${words}</button>`;
  write(document.querySelector(".chips"), html`${chip("All games", 0)}${playing.map(one => chip(clubs(one.id), one.id))}`);
  $("big").setAttribute("aria-checked", bigOnly);
  const own = filtered(matchup, points);
  graph.show({points, plays: own.filter(play => play.effect !== undefined), names: matchup.sides.map(side => side.name), extent: range, picked});
  const whole = graph.follows && !graph.zoomed;
  const spans = [
    !onlyGame && days().length > 1 && ["Week", "week", whole && week],
    [onlyGame ? "Game" : "Day", "day", whole && (onlyGame || !week)],
    ...SPANS.map(([words, width]) => [words, width, graph.follows && graph.zoomed && graph.width === width]),
  ].filter(Boolean);
  write(document.querySelector(".span"), html`${spans.map(([words, width, on]) => html`<button type="button" data-span="${width}" aria-pressed="${!!on}">${words}</button>`)}`);
  drawList(matchup, own.filter(play => play.at >= graph.from && play.at <= graph.to));
}

function drawList(matchup, own) {
  const rows = own.toReversed(), size = play => play.effect === undefined ? -1 : Math.abs(play.effect);
  if (biggest) rows.sort((a, b) => size(b) - size(a));
  const began = days(), day = play => began.findLast(at => at <= play.at) ?? began[0];
  const several = new Set(own.map(day)).size > 1;
  const number = play => play.effect === undefined ? html`<small class="none">n/a</small>`
    : Math.abs(play.effect) < 0.0005 ? html`<span class="none">0</span>` : mark(play, matchup);
  const row = play => {
    const why = reasons(play, matchup, 3);
    return html`<button type="button" class="play${play.id === picked && " picked"}" data-play="${play.id}">${number(play)}<span>${worded(play, matchup)}<small>${several && weekday(day(play)) + " "}${where(play)}${play.plays > 1 && ` · ${play.plays} plays together`}${why.length > 0 && " · "}${why}</small></span><span class="after ${play.chance >= 0.5 ? "left" : "right"}">${play.chance != null && Math.round(100 * Math.max(play.chance, 1 - play.chance)) + "%"}</span></button>`;
  };
  write($("list"), html`<div class="count"><span>${plural(rows.length, bigOnly ? "big play" : "play")}${graph.data && graph.zoomed && `, ${time(graph.from)} to ${time(graph.to)}`}</span><span class="sort">${[["Newest", false], ["Biggest", true]].map(([words, on]) => html`<button type="button" data-sort="${words}" aria-pressed="${on === biggest}">${words}</button>`)}</span></div>
    ${rows.length > 0 && rows[0].chance != null && html`<div class="hint"><span>By each name: change in expected points</span><span>Odds after</span></div>`}
    ${rows.slice(0, listed).map(row)}
    ${rows.length > listed && html`<button type="button" class="more" data-more>Show more</button>`}`);
}

function drawEvery(all, quick) {
  const behind = all.map(one => one.behind).filter(Boolean).sort((a, b) => a.since - b.since)[0];
  const {words, state} = pill(behind);
  write($("now"), html`<span class="live ${state}">${words}</span><span>${lost && !troubled ? LOST : period()}</span>`);
  const box = $("every");
  if (cards.length !== all.length || all.some((one, n) => cards[n].id !== one.id)) {
    write(box, html`${all.map(one => html`<button type="button" class="card" data-matchup="${one.id}"><span class="top"><span class="face-box"></span><span><span class="read"></span><span class="name cut"></span><span class="margin"></span></span></span><span class="score"></span><svg class="spark" aria-hidden="true"></svg><span class="last"></span></button>`)}`);
    cards = [...box.children].map((node, n) => {
      const dial = new ChanceDial(node.querySelector(".face-box"), 40 * n);
      dial.svg.classList.add("plain");
      return {id: all[n].id, node, dial, part: Object.fromEntries(["read", "name", "margin", "score", "spark", "last"].map(name => [name, node.querySelector("." + name)]))};
    });
  }
  const range = extent();
  all.forEach((one, n) => {
    const {node, dial, part} = cards[n], ahead = one.odds ? leader(one.chance - 0.5, one) : null;
    node.classList.toggle("bare", !one.odds);
    if (one.odds) dial.show(one.chance, quick);
    part.read.className = `read ${ahead?.side ?? ""}`;
    write(part.read, one.odds ? reading(one) : html``);
    part.name.className = `name cut ${ahead?.side ?? ""}`;
    part.name.textContent = ahead?.name ?? (one.winner ? one.winner.name + " won" : one.decision === "TIE" ? "Tie" : one.sides[1] ? "No odds yet" : "No opponent");
    write(part.margin, one.odds ? gauge(one) : html``);
    write(part.score, banked(one));
    const play = latestBig(one);
    write(part.last, play ? html`<span class="cut">${worded(play, one)}</span>${mark(effectOf(play, one), one)}` : html``);
    if (range) spark(part.spark, line(one), range, "spark" + n);
  });
}

function drawTabs() {
  page.dataset.tab = tab;
  write($("tabs"), html`${[["games", "Games"], ["plays", "Plays"], ["players", "Players"]].map(([key, words]) => html`<button type="button" role="tab" aria-selected="${key === tab}" data-tab="${key}">${words}</button>`)}`);
}

// `quick` moves the needles fast, as after a play. `again` puts the games back in order.
function draw({quick = false, again = false} = {}) {
  const ready = data?.matchups?.length;
  page.hidden = !ready;
  const status = troubled && !data ? troubled
    : !data?.season ? "No history yet. " + (preview ? "Run just agent in this checkout. " : "") + "This page fills in after the recorder’s first poll."
    : !data.matchups ? "No matchup recorded yet." : ready ? "" : period() + " · No matchups scheduled.";
  // Writing the same text again could have a screen reader repeat it.
  if ($("status").textContent !== status) $("status").textContent = status;
  $("league").textContent = [data?.league, data?.season, preview && "Local preview"].filter(Boolean).join(" · ");
  if (!ready) return;
  const all = matchups(), whole = choice === "all", matchup = whole ? null : chosen(all);
  page.classList.toggle("whole", whole);
  drawStrip(all, matchup);
  if (whole) return drawEvery(all, quick);
  drawTabs();
  drawHero(matchup, quick || fresh(latestBig(matchup)));
  drawWhy(matchup);
  drawGames(matchup, again);
  drawPlayers(matchup);
  drawStory();
}

// Adds what the view says of each game's latest play to what is known of the week.
function count({forecast, games}, opened) {
  if (!forecast) return;
  for (const game of games) {
    if (game.play === undefined) continue;
    const was = plays.get(game.play);
    // ESPN's ids rise through a game, so any other play here that is later than
    // `before` has been taken back.
    for (const one of plays.values()) {
      if (one.game === game.id && one.id > (game.before ?? 0) && one.id !== game.play) plays.delete(one.id);
    }
    // After the model restarts it knows nothing of the last play.
    if (was && !Object.keys(game.found).length) continue;
    plays.set(game.play, {
      id: game.play, game: game.id, at: was?.at ?? forecast.at,
      ...Object.fromEntries(["played_at", "said", "who", "plays", "effects", "found", "changes"].map(name => [name, game[name]])),
    });
    if (!arrived.has(game.play) && Object.values(game.effects).some(effect => Math.abs(effect) >= BIG)) {
      arrived.set(game.play, opened ? -Infinity : performance.now());
    }
  }
}

function extend({forecast, matchups: all = []}) {
  const odds = all.filter(one => one.odds);
  if (!forecast || !odds.length) return;
  if (forecast.at < kickoff) {
    original = Object.fromEntries(odds.filter(one => one.home.projected != null).map(one => [one.home.team, [one.home.projected, one.away.projected]]));
  }
  const point = [forecast.at, Object.fromEntries(odds.map(one => [one.home.team, one.odds.win_chance]))];
  const last = chances.at(-1)?.[0];
  if (last === forecast.at) chances.pop();
  if (last === undefined || last <= forecast.at) chances.push(point);
}

let selected = Number(requested.team);
let player = Number(requested.player) || 0;
let restored = false;

function save(action = "pushState") {
  if (!restored) return;
  const state = {season: data.season, ...(data.week && {week: data.week}), team: selected, matchup: choice};
  if (choice !== "all") {
    if (tab !== "games") state.tab = tab;
    if (tab === "players" && player) state.player = player;
    if (tab === "plays") {
      if (onlyGame) state.game = onlyGame;
      if (picked) state.play = picked;
    }
  }
  navigate(state, action);
}

function restore() {
  if (!data?.matchups?.length || restored) return;
  restored = true;
  const all = matchups();
  const focused = all.find(one => one.sides.some(side => side?.team === selected));
  const explicit = all.find(one => String(one.id) === requested.matchup);
  const mine = all.find(one => one.sides.some(side => side?.mine));
  const whole = requested.matchup === "all" || !Object.keys(requested).length && choice === "all";
  const previous = Object.keys(requested).length ? null : all.find(one => String(one.id) === choice);
  const pair = explicit ?? focused ?? previous ?? mine ?? all[0];
  if (selected && !focused || explicit && selected && explicit !== focused || requested.matchup && !whole && !explicit) {
    notice("That team or matchup is unavailable this week. Showing all matchups.");
    choice = "all";
    selected = focusTeam((mine ?? all[0]).sides, 0);
    player = 0;
  } else {
    choice = whole ? "all" : String(pair.id);
    selected = focusTeam(pair.sides, selected);
    tab = requested.tab ?? (player ? "players" : requested.game || requested.play ? "plays" : "games");
    onlyGame = Number(requested.game) || 0;
    picked = Number(requested.play) || 0;
    if (player && !pair.starters.has(player)) {
      notice("That player is unavailable in this lineup.");
      player = 0;
    }
    if (onlyGame && (!startersIn(onlyGame, pair).length || !data.games.some(game => game.id === onlyGame))) {
      notice("That game is unavailable for this matchup.");
      onlyGame = 0;
    }
    const play = plays.get(picked);
    if (picked && (!play || onlyGame && play.game !== onlyGame || !startersIn(play.game, pair).length)) {
      notice("That play is unavailable for this matchup.");
      picked = 0;
    }
    if (picked || onlyGame) {
      week = true;
      bigOnly = false;
      listed = Math.max(listed, plays.size);
    }
  }
  save("replaceState");
  requestAnimationFrame(() => {
    $("strip").querySelector('[aria-pressed="true"]')?.scrollIntoView({block:"nearest", inline:"nearest"});
    if (tab !== "games") {
      settle();
      const focus = document.querySelector(".man[aria-pressed=true], .play.picked");
      focus?.scrollIntoView({block:"center"});
    }
  });
}

let opening = true; // whether the page is just being looked at
let asked = 0, remembered = false;

// What went before is asked for at every connection, since nothing that came while the
// page was hidden is sent again.
async function remember() {
  const turn = ++asked;
  let past;
  try {
    past = await (await ask("/matchup/week", AbortSignal.timeout(20_000))).json();
  } catch {
    if (turn !== asked) return;
    lost = true;
    if (data) draw();
    setTimeout(() => turn === asked && !document.hidden && remember(), 5000);
    return;
  }
  if (turn !== asked) return;
  lost = false;
  remembered = true;
  if (!past.chances) {
    if (data) {
      restore();
      draw();
    }
    return;
  }
  if (data && (past.period !== data.period || past.week !== data.week)) return;
  chances = past.chances;
  original = past.projected ?? {};
  kickoff = past.kickoff ?? 0;
  const known = [...plays.values()];
  plays.clear();
  for (const {play, ...one} of past.plays ?? []) {
    plays.set(play, {id: play, ...one});
    arrived.set(play, arrived.get(play) ?? -Infinity);
  }
  // Plays the stream gave while this was on its way.
  const newest = (past.plays ?? []).at(-1)?.at ?? 0;
  for (const one of known) if (one.at > newest) plays.set(one.id, one);
  if (!data) return;
  restore();
  count(data, true);
  extend(data);
  draw();
}

function live() {
  follow("/matchup/stream", {
    take(view) {
      if (data && view.week && (data.period !== view.period || data.week !== view.week)) {
        if (requested.week) return location.reload();
        if (restored) {
          location.replace(destination("matchup", changeWeek({team:selected,matchup:choice},view.week)));
          return;
        }
        remember();
        chances = [];
        original = {};
        kickoff = 0;
        plays.clear();
      }
      if (requested.week && view.week && Number(requested.week) !== view.week) return location.reload();
      data = {...view, games: view.games ?? []};
      // The stream can arrive before the history that proves a linked play exists.
      if (!requested.play || remembered || plays.has(Number(requested.play))) restore();
      count(data, opening);
      extend(data);
      draw({quick: opening, again: opening});
      opening = false;
    },
    opened: remember,
    heard(trouble, since) {
      const words = trouble && (since ? `Updates stopped at ${time(since / 1000)}. ${trouble}` : trouble);
      if (words === troubled) return;
      troubled = words;
      draw();
    },
  });
}

async function start() {
  if (!requested.week && !requested.season) {
    weeks().catch(() => {});
    return live();
  }
  try {
    const schedule = await weeks();
    if (requested.season && requested.season != schedule.season ||
        requested.week && !schedule.weeks?.some(w => w.week == requested.week)) {
      notice("That week is unavailable. Showing the current week.");
      for (const key of Object.keys(requested)) delete requested[key];
      selected = player = 0;
      return live();
    }
    if (!requested.week || requested.week == schedule.current) return live();
    const past = await (await ask("/matchup/history?week=" + requested.week)).json();
    data = {...past, archive:true};
    week = true;
    chances = past.chances;
    original = past.projected;
    kickoff = past.kickoff;
    for (const {play, ...one} of past.plays) plays.set(play, {id:play, ...one});
    restore();
    draw({quick:true, again:true});
  } catch (error) {
    $("status").textContent = error instanceof Refused ? error.message : "Couldn’t load this week. Refresh to try again.";
  }
}
start();

document.addEventListener("visibilitychange", () => {
  if (document.hidden) opening = true;
});

// Ages and how far behind the odds are go on by themselves, and a mark runs out.
setInterval(() => {
  if (data?.archive || !data?.matchups?.length) return;
  const all = matchups();
  if (page.classList.contains("whole")) return drawEvery(all);
  drawHero(chosen(all), fresh(latestBig(chosen(all))));
  drawWhy(chosen(all));
}, 1000);

const behavior = () => still.matches ? "auto" : "smooth";

// On a phone a tab opens with its own content at the top, under the little dial.
function settle() {
  const tabs = $("tabs");
  if (getComputedStyle(tabs).position !== "sticky") return;
  // While stuck, the tabs measure where they are held and not where they belong.
  tabs.classList.add("loose");
  const top = tabs.getBoundingClientRect().top + scrollY - 48;
  tabs.classList.remove("loose");
  scrollTo({top: tab === "games" ? 0 : top, behavior: behavior()});
}

function open(next) {
  tab = next;
  listed = PAGE;
  draw();
  $("list").scrollTop = 0;
  settle();
}

page.addEventListener("click", event => {
  const hit = name => event.target.closest(`[data-${name}]`)?.dataset[name];
  if (hit("matchup") !== undefined) {
    choice = hit("matchup");
    notice("");
    sessionStorage.setItem(CHOICE, choice);
    const pair = matchups().find(one => String(one.id) === choice);
    if (pair) selected = focusTeam(pair.sides, selected);
    player = 0;
    onlyGame = picked = 0;
    order = [];
    graph.read(null);
    graph.reset();
    draw({quick: true, again: true});
    scrollTo({top: 0});
    for (const id of ["hero", "games", "players", "list"]) $(id).scrollTop = 0;
  } else if (hit("player")) {
    player = player === Number(hit("player")) ? 0 : Number(hit("player"));
    tab = "players";
    draw();
  } else if (event.target.closest(".little")) {
    scrollTo({top: 0, behavior: behavior()});
  } else if (hit("fold") !== undefined) {
    localStorage.setItem(OPEN, marginDial ? "0" : "1");
    draw();
  } else if (event.target.closest("#live")) {
    about = !about;
    draw();
  } else if (event.target.closest("#why")) {
    picked = latestBig(chosen(matchups()))?.id ?? 0;
    onlyGame = 0;
    bigOnly = true;
    biggest = false;
    week = plays.get(picked)?.at < days().at(-1);
    graph.reset();
    open("plays");
  } else if (hit("game")) {
    picked = 0;
    onlyGame = Number(hit("game"));
    bigOnly = false;
    graph.reset();
    open("plays");
  } else if (hit("only")) {
    picked = 0;
    onlyGame = Number(hit("only"));
    tab = "plays";
    listed = PAGE;
    draw();
  } else if (event.target.closest("#big")) {
    bigOnly = !bigOnly;
    listed = PAGE;
    drawStory();
  } else if (hit("sort")) {
    biggest = hit("sort") === "Biggest";
    listed = PAGE;
    drawStory();
    $("list").scrollTop = 0;
  } else if (hit("span")) {
    const span = hit("span"), all = span === "day" || span === "week";
    if (all) week = span === "week";
    graph.data.extent = extent();
    graph.look(all ? Infinity : Number(span), undefined, true);
  } else if (hit("play")) {
    tab = "plays";
    const play = plays.get(Number(hit("play")));
    picked = picked === play.id ? 0 : play.id;
    const near = !graph.data || graph.to - graph.from <= 2400 && play.at >= graph.from && play.at <= graph.to;
    // Going to where it was would take the rest of the biggest off the list.
    if (picked && !near && !biggest && !$("story").hidden) graph.look(1200, play.at + 600, true);
    else drawStory();
  } else if (hit("more") !== undefined) {
    listed += 2 * PAGE;
    drawStory();
  } else if (hit("go")) {
    open(hit("go"));
  } else if (hit("tab") && event.target.closest("#tabs")) {
    open(hit("tab"));
  } else return;
  save();
});

addEventListener("scroll", () => page.classList.toggle("past", $("score").getBoundingClientRect().top < 20), {passive: true});
roomy.addEventListener("change", () => draw());
