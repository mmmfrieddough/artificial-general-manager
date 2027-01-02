// The same query travels to Season and back, including the place to resume.
const fields = ["season", "week", "team", "matchup", "tab", "game", "player", "play"];

export function destination(page, target = {}) {
  if (!["matchup", "season", "sources"].includes(page)) return null;
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(target)) {
    if (!fields.includes(key) || page === "sources") return null;
    if (key === "tab") {
      if (!["games", "plays", "players"].includes(value)) return null;
    } else if (key !== "matchup" || value !== "all") {
      if (["team", "week", "matchup"].includes(key) && String(value).length > 10) return null;
      // ESPN gives team defenses negative player IDs.
      if (!["number", "string"].includes(typeof value) || !(key === "player" ? /^-?[1-9]\d*$/ : /^[1-9]\d*$/).test(value) || !Number.isSafeInteger(Number(value))) return null;
    }
    query.set(key, value);
  }
  const {matchup, tab, game, player, play} = target;
  if (matchup === "all" && (tab || game || player || play)) return null;
  if (player && (game || play || tab && tab !== "players")) return null;
  if ((game || play) && tab && tab !== "plays") return null;
  return "/" + page + (query.size ? "?" + query : "");
}

export function parseTarget(page, search) {
  const query = new URLSearchParams(search);
  const target = Object.fromEntries(query);
  return query.size === Object.keys(target).length && destination(page, target) ? target : null;
}

export function changeWeek({season, team, matchup}, week) {
  return {...(season && {season}), ...(week && {week}), ...(team && {team}), ...(matchup === "all" && {matchup})};
}

export function focusTeam(sides, selected) {
  return sides.some(side => side?.team === selected) ? selected
    : sides.find(side => side?.mine)?.team ?? sides[0].team;
}

export function selectMatchup(all, requested, previous) {
  const selected = Number(requested.team);
  const focused = all.find(one => one.sides.some(side => side?.team === selected));
  const id = Object.keys(requested).length ? requested.matchup : previous;
  const explicit = all.find(one => String(one.id) === id);
  const mine = all.find(one => one.sides.some(side => side?.mine));
  const whole = id === "all";
  // Showing the slate for a missing pairing must not select All for later weeks.
  if (selected && !focused) {
    // A team alone is a preference carried between weeks.
    const {matchup, tab, game, player, play} = requested;
    const unavailable = Boolean((matchup && !whole) || tab || game || player || play);
    return {team: selected, matchup: whole ? "all" : null, unavailable};
  }
  if (explicit && selected && explicit !== focused || requested.matchup && !whole && !explicit) {
    return {team: focusTeam((mine ?? all[0]).sides, 0), matchup: "all", unavailable: true};
  }
  const pair = explicit ?? focused ?? mine ?? all[0];
  return {pair, team: focusTeam(pair.sides, selected), matchup: whole ? "all" : String(pair.id)};
}
