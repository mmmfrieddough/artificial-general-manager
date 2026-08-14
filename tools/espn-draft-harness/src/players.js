'use strict';
/**
 * Player index built from the two captured artifacts.
 *
 * `kona_edit_draft_strategy` carries ranks, projections, and eligible slots but
 * is league-scoped; `players_wl` carries names for the full universe. Ranks are
 * format-keyed rather than league-computed (espn-draft-api.md §9.2), so the
 * cached index is reusable across leagues and seasons within a season's data.
 */

const fs = require('fs');
const path = require('path');

const ART = path.join(__dirname, '..', 'artifacts');

const POS = {
  1: 'QB', 2: 'RB', 3: 'WR', 4: 'TE', 5: 'K', 16: 'DST',
  7: 'OP', 9: 'DL', 10: 'LB', 11: 'DB', 12: 'DB', 13: 'DL', 14: 'DB', 15: 'LB',
};

// A compact index derived from the raw captures, committed so the tool runs
// with no network and without multi-megabyte ESPN payloads in the repository.
const INDEX_FILE = path.join(__dirname, '..', 'data', 'player-index.json');

let INDEX = null;

function loadCompact() {
  const rows = JSON.parse(fs.readFileSync(INDEX_FILE, 'utf8'));
  const byId = new Map();
  for (const r of rows) {
    byId.set(r.i, {
      id: r.i, name: r.n, pos: r.p, posId: null,
      eligibleSlots: r.e || [], rank: r.r, rankPPR: r.r,
      proj: r.j, auction: 0, injuryStatus: null, active: true,
    });
  }
  return byId;
}

function order(byId) {
  const ordered = [...byId.values()].sort((a, b) => {
    if (a.rank != null && b.rank != null) return a.rank - b.rank;
    if (a.rank != null) return -1;
    if (b.rank != null) return 1;
    return (b.proj ?? 0) - (a.proj ?? 0);
  });
  ordered.forEach((p, i) => { p.boardIndex = i; });
  return ordered;
}

function load() {
  if (INDEX) return INDEX;

  // Prefer raw captures when present; otherwise use the committed index.
  if (!fs.existsSync(path.join(ART, 'kona_edit_draft_strategy.json'))) {
    const byId = loadCompact();
    INDEX = { byId, ordered: order(byId) };
    return INDEX;
  }

  const kona = JSON.parse(fs.readFileSync(path.join(ART, 'kona_edit_draft_strategy.json'), 'utf8'));
  const wl = JSON.parse(fs.readFileSync(path.join(ART, 'players_wl.json'), 'utf8'));

  const byId = new Map();

  for (const row of kona.players || []) {
    const p = row.player || {};
    const proj = (p.stats || []).find((s) => s.statSourceId === 1 && s.statSplitTypeId === 0);
    byId.set(p.id, {
      id: p.id,
      name: p.fullName || [p.firstName, p.lastName].filter(Boolean).join(' ') || String(p.id),
      pos: POS[p.defaultPositionId] || `pos${p.defaultPositionId}`,
      posId: p.defaultPositionId,
      eligibleSlots: p.eligibleSlots || [],
      rank: p.draftRanksByRankType?.STANDARD?.rank ?? null,
      rankPPR: p.draftRanksByRankType?.PPR?.rank ?? null,
      proj: proj?.appliedTotal ?? null,
      auction: row.draftAuctionValue ?? 0,
      injuryStatus: p.injuryStatus || null,
      active: p.active !== false,
    });
  }

  for (const p of wl) {
    if (byId.has(p.id)) {
      const e = byId.get(p.id);
      if (!e.name || /^\d+$/.test(e.name)) e.name = p.fullName;
      continue;
    }
    byId.set(p.id, {
      id: p.id,
      name: p.fullName || String(p.id),
      pos: POS[p.defaultPositionId] || `pos${p.defaultPositionId}`,
      posId: p.defaultPositionId,
      eligibleSlots: p.eligibleSlots || [],
      rank: null, rankPPR: null, proj: null, auction: 0,
      injuryStatus: null, active: true,
    });
  }

  // A single ordering used everywhere the harness needs "who is best".
  // Ranked players first in rank order, then unranked by projection.
  const ordered = [...byId.values()].sort((a, b) => {
    if (a.rank != null && b.rank != null) return a.rank - b.rank;
    if (a.rank != null) return -1;
    if (b.rank != null) return 1;
    return (b.proj ?? 0) - (a.proj ?? 0);
  });
  ordered.forEach((p, i) => { p.boardIndex = i; });

  INDEX = { byId, ordered };
  return INDEX;
}

const get = (id) => load().byId.get(Number(id)) || null;

const name = (id) => {
  const n = Number(id);
  if (n < 0) return `D/ST ${n}`;
  const p = get(n);
  return p ? `${p.name} (${p.pos}${p.rank ? ` r${p.rank}` : ''})` : `player ${n}`;
};

/** Board in rank order, filtered. */
function board({ exclude = new Set(), pos = null, minRank = null, maxRank = null } = {}) {
  return load().ordered.filter((p) => {
    if (exclude.has(p.id)) return false;
    if (pos && p.pos !== pos) return false;
    if (minRank != null && (p.rank == null || p.rank < minRank)) return false;
    if (maxRank != null && (p.rank == null || p.rank > maxRank)) return false;
    return true;
  });
}

/** Best undrafted player, optionally respecting simple positional caps. */
function bestAvailable(drafted, { caps = null, roster = null } = {}) {
  for (const p of load().ordered) {
    if (drafted.has(p.id)) continue;
    if (p.rank == null && p.proj == null) continue;
    if (caps && roster) {
      const cap = caps[p.pos];
      if (cap != null && (roster[p.pos] || 0) >= cap) continue;
    }
    return p;
  }
  return null;
}

module.exports = { load, get, name, board, bestAvailable, POS };
