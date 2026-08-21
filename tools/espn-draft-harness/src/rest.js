'use strict';
/**
 * The REST half of the ESPN draft simulator.
 *
 * An agent talks to two surfaces, not one: the socket carries the live draft,
 * and REST carries scheduling, pre-draft strategy, the player pool, and the
 * post-draft record. Simulating only the socket would let agent code be written
 * against a world where the awkward parts of REST do not exist — and the
 * awkward parts are precisely where this API costs time:
 *
 *   - `draftStrategy` becomes read-only at `availableDate`, an hour before a
 *     snake draft, not at draft time (§5.3)
 *   - `mDraftDetail` reports nothing at all during a live draft and everything
 *     at completion (§4.1)
 *   - D/ST pick records carry **negative** player ids (§4.3), so a `playerId > 0`
 *     filter drops every defence and looks like the record omitting them
 *
 * Each of those is reproduced here so agent code meets them locally rather than
 * during a draft that cannot be repeated.
 */

const http = require('http');

const POSITION_ID = { QB: 1, RB: 2, WR: 3, TE: 4, K: 5, DST: 16 };
// Roster slot index (§6.7) -> REST lineupSlotId, default lineup layout.
const INDEX_TO_LINEUP = { 1: 0, 2: 2, 3: 2, 4: 4, 5: 4, 6: 6, 7: 23, 8: 16, 9: 17 };
for (let i = 10; i <= 16; i += 1) INDEX_TO_LINEUP[i] = 20;

const json = (res, status, body) => {
  const payload = JSON.stringify(body);
  res.writeHead(status, { 'content-type': 'application/json', 'content-length': Buffer.byteLength(payload) });
  res.end(payload);
};

const espnError = (res, status, type, message) =>
  json(res, status, {
    messages: [message],
    details: [{ message, shortMessage: message, type, resolution: null, metaData: null }],
  });

/**
 * @param draft   the MockDraft engine instance
 * @param cfg     {leagueId, season, teams, rounds, draftDate, availableDate}
 */
function createRestServer(draft, cfg) {
  const strategies = draft.preDraft;

  const settings = () => ({
    size: cfg.teams,
    name: 'AGM Simulator League',
    draftSettings: {
      auctionBudget: 200,
      availableDate: cfg.availableDate,
      date: cfg.draftDate,
      isTradingEnabled: false,
      keeperCount: 0,
      keeperCountFuture: 0,
      keeperOrderType: 'TRADITIONAL',
      leagueSubType: 'NONE',
      orderType: 'DRAFT_START',
      pickOrder: [...Array(cfg.teams).keys()].map((i) => i + 1),
      timePerSelection: Math.round(draft.pickMs / 1000),
      type: 'SNAKE',
    },
  });

  const teamsView = () =>
    [...Array(cfg.teams).keys()].map((i) => {
      const id = i + 1;
      const s = strategies[id] || {};
      return {
        id,
        abbrev: `T${id}`,
        owners: [`{SIM-OWNER-${id}}`],
        draftStrategy: {
          draftList: (s.draftList || []).map((playerId) => ({ auctionValue: 0, playerId })),
          excludedPlayerIds: s.excludedPlayerIds || [],
          positionStrategy: s.positionStrategy || [],
          roundStrategy: s.roundStrategy || [],
        },
      };
    });

  /**
   * `picks` is pre-populated with every slot before the draft begins, unfilled
   * entries carrying playerId -1 — so array length is useless as progress and a
   * consumer must count `playerId !== -1`.
   *
   * NOT `playerId > 0`. D/ST carry **negative** ids (§4.3), so a positive-id
   * filter silently drops every defence — which is exactly the bug that made
   * this project believe for four runs that ESPN omitted them.
   */
  const draftDetail = () => {
    const total = cfg.teams * cfg.rounds;
    const complete = Boolean(draft.complete);
    const picks = [];
    for (let i = 0; i < total; i += 1) {
      const order = draft.order[i];
      const made = complete ? draft.picks[i] : null;
      // During a live draft REST reports nothing (§4.1). The completed record
      // reports every pick including defences.
      const filled = Boolean(made);
      picks.push({
        autoDraftTypeId: filled ? (made.auto ?? 0) : 0,
        bidAmount: 0,
        id: i + 1,
        keeper: false,
        lineupSlotId: filled ? (INDEX_TO_LINEUP[made.slot] ?? 20) : 0,
        nominatingTeamId: 0,
        overallPickNumber: i + 1,
        playerId: filled ? made.playerId : -1,
        reservedForKeeper: false,
        roundId: Math.floor(i / cfg.teams) + 1,
        roundPickNumber: (i % cfg.teams) + 1,
        teamId: order,
        tradeLocked: false,
      });
    }
    return { drafted: complete, inProgress: Boolean(draft.startedAt) && !complete, picks };
  };

  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    const p = url.pathname;
    const views = url.searchParams.getAll('view');

    // draftSecurity — a bare integer, and it may legitimately be negative.
    const sec = p.match(/\/leagues\/(\d+)\/teams\/(\d+)\/draftSecurity$/);
    if (sec) {
      res.writeHead(200, { 'content-type': 'text/plain' });
      return res.end(String(draft.draftSecurity ?? -726118791));
    }

    // draftStrategy write — locked once the room opens.
    const teamWrite = p.match(/\/leagues\/(\d+)\/teams\/(\d+)$/);
    if (teamWrite && req.method === 'POST') {
      let body = '';
      req.on('data', (d) => { body += d; });
      return req.on('end', () => {
        if (Date.now() >= cfg.availableDate) {
          return espnError(res, 409, 'DRAFT_ALREADY_INPROGRESS', 'Draft is already in progress.');
        }
        let parsed;
        try { parsed = JSON.parse(body); } catch { return espnError(res, 400, 'BAD_REQUEST', 'Malformed body.'); }
        const teamId = Number(teamWrite[2]);
        const ds = parsed.draftStrategy || {};
        const cur = strategies[teamId] || (strategies[teamId] = {});
        // Whole-list replacement; a draftList-only write leaves exclusions alone.
        if (ds.draftList) cur.draftList = ds.draftList.map((x) => x.playerId);
        if (ds.excludedPlayerIds) cur.excludedPlayerIds = ds.excludedPlayerIds;
        if (ds.positionStrategy) cur.positionStrategy = ds.positionStrategy;
        if (ds.roundStrategy) cur.roundStrategy = ds.roundStrategy;
        return json(res, 200, {
          abbrev: `T${teamId}`,
          divisionId: 0,
          draftStrategy: {
            draftList: (cur.draftList || []).map((playerId) => ({ auctionValue: 0, playerId })),
            excludedPlayerIds: cur.excludedPlayerIds || [],
            positionStrategy: cur.positionStrategy || [],
            roundStrategy: cur.roundStrategy || [],
          },
        });
      });
    }

    // ESPN sends `{}` here for a team the session does not own, and `{}` is
    // truthy. The harness has no session identity, so it populates every team
    // and cannot reproduce that (`espn-draft-strategy-writes.md` §9).
    if (teamWrite) {
      const mine = teamsView().find((t) => t.id === Number(teamWrite[2]));
      if (!mine) return espnError(res, 404, 'GENERAL_NOT_FOUND', 'Not Found');
      return json(res, 200, mine);
    }

    // The player pool. An agent needs a board before it needs a draft, and
    // serving the real captured artifacts means board code can be built and
    // exercised with no network and no scheduled league.
    if (/\/seasons\/\d+\/players$/.test(p)) {
      return json(res, 200, draft.pool.map((x) => ({
        id: x.id, fullName: x.name ?? String(x.id),
        defaultPositionId: POSITION_ID[x.pos] ?? 0,
        eligibleSlots: x.eligibleSlots || [],
        ownership: { percentOwned: 0 },
      })));
    }
    if (views.includes('kona_player_info_edit_draft_strategy')) {
      return json(res, 200, {
        players: draft.pool.map((x, i) => ({
          draftAuctionValue: 0,
          player: {
            id: x.id,
            fullName: x.name ?? String(x.id),
            defaultPositionId: POSITION_ID[x.pos] ?? 0,
            eligibleSlots: x.eligibleSlots || [],
            active: true, injured: false, injuryStatus: 'ACTIVE', droppable: true,
            draftRanksByRankType: {
              STANDARD: { rank: i + 1 }, PPR: { rank: i + 1 },
              ELIMINATION: { rank: i + 1 }, SUPERFLEX: { rank: i + 1 },
            },
            // statSourceId 1 is the projection an agent should read (§8).
            stats: [{
              id: '102026', statSourceId: 1, statSplitTypeId: 0,
              seasonId: Number(cfg.season), scoringPeriodId: null,
              appliedTotal: Math.max(0, 400 - i * 0.5), externalId: String(cfg.season),
            }],
          },
        })),
      });
    }

    const league = p.match(/\/leagues\/(\d+)$/);
    if (league) {
      const out = { gameId: 1, id: Number(league[1]), seasonId: Number(cfg.season), segmentId: 0, scoringPeriodId: 0 };
      if (views.includes('mSettings') || !views.length) out.settings = settings();
      if (views.includes('mTeam')) out.teams = teamsView();
      if (views.includes('mDraftDetail') || views.includes('draftInit')) out.draftDetail = draftDetail();
      if (views.includes('draftInit')) { out.teams = teamsView(); out.status = { isFull: true, teamsJoined: cfg.teams }; }
      if (!out.status) out.status = { isFull: true, teamsJoined: cfg.teams, currentMatchupPeriod: 1 };
      return json(res, 200, out);
    }

    return espnError(res, 404, 'NOT_FOUND', 'No such resource.');
  });

  return server;
}

module.exports = { createRestServer, POSITION_ID, INDEX_TO_LINEUP };
