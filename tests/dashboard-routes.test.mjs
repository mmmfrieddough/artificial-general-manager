import assert from "node:assert/strict";
import test from "node:test";
import {changeWeek, destination, focusTeam, parseTarget, selectMatchup} from "../services/fantasy-dashboard/src/fantasy_dashboard/routes.mjs";

test("Season keeps a play and its matchup, moving weeks follows the same team", () => {
  const target = {season: "2026", week: "14", matchup: "41", team: "2", tab: "plays", game: "1", play: "1001"};
  const path = destination("season",target);
  const back = parseTarget("season", new URL(path,"https://example.test").search);
  assert.deepEqual(back,target);
  assert.equal(destination("matchup",changeWeek(back,15)), "/matchup?season=2026&week=15&team=2");
  assert.equal(destination("matchup",changeWeek({...back,matchup:"all"},15)), "/matchup?season=2026&week=15&team=2&matchup=all");
  assert.equal(destination("matchup",{player:-16002}),"/matchup?player=-16002");
});

test("malformed, conflicting, and private fields stay out of links", () => {
  for (const query of ["?week=0", "?team=12345678901", "?week=2&week=3", "?matchup=all&player=1", "?game=4&tab=players", "?tab=unknown", "?tgWebAppData=token","?league=7","?play=1.5","?player=1&play=2"]) {
    assert.equal(parseTarget("matchup",query),null);
  }
});

test("selecting a pairing keeps the chosen team or returns to the bound away team", () => {
  const pair = [{team: 1}, {team: 2, mine: true}];
  assert.equal(focusTeam(pair, 1), 1);
  assert.equal(focusTeam(pair, 3), 2);
  assert.equal(focusTeam([{team: 3}, null], 2), 3);
});

test("a week without the selected team only shows All for that week", () => {
  const future = [{id: 41, sides: [{team: 3}, null]}];
  const current = [{id: 1, sides: [{team: 1}, {team: 2, mine: true}]}];
  const missing = selectMatchup(future, {team: "2"}, null);
  assert.deepEqual(missing, {team: 2, matchup: null, unavailable: false});
  assert.equal(selectMatchup(current, changeWeek(missing, 15), null).pair, current[0]);

  const all = selectMatchup(future, {team: "2", matchup: "all"}, null);
  assert.equal(all.unavailable, false);
  assert.equal(selectMatchup(current, changeWeek(all, 15), null).matchup, "all");
  assert.equal(selectMatchup(future, {team: "3"}, null).pair, future[0]);
});

test("missing explicit matchup and detail links still report an unavailable destination", () => {
  const games = [{id: 41, sides: [{team: 3}, null]}];
  for (const target of [{matchup: "42"}, {tab: "plays"}, {game: "7"}, {player: "8"}, {play: "9"}]) {
    assert.equal(selectMatchup(games, {team: "2", ...target}, null).unavailable, true);
  }
  assert.equal(selectMatchup(games, {matchup: "42"}, null).unavailable, true);
});
