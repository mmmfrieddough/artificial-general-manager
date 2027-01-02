import assert from "node:assert/strict";
import test from "node:test";
import {changeWeek, destination, focusTeam, parseTarget} from "../services/fantasy-dashboard/src/fantasy_dashboard/routes.mjs";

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
