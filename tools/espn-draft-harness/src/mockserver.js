'use strict';
/**
 * A local stand-in for ESPN's draft server.
 *
 * Its purpose is development: a real draft has to be scheduled, needs four
 * owners, runs once, and cannot be replayed. Agent code needs to be exercised
 * far more often than that, so this reproduces the parts of ESPN an agent
 * touches — the socket here, REST in `rest.js` — closely enough that code
 * written against it works against the real thing.
 *
 * Fidelity is the whole point, including the inconvenient behaviour. A
 * simulator that is politely well-behaved would let agent code be written for a
 * world that does not exist. So this one discards unterminated frames, refuses
 * ASSIGN unless paused, latches autopick after a missed clock, evicts a second
 * session for the same team, and drops silent clients.
 *
 * `PROVEN` is observed ESPN behaviour, cited to the research document; changing
 * an entry means new evidence. `HYPOTHESES` covers behaviour we have not yet
 * established — the defaults are guesses and carry no evidentiary weight, and
 * are switchable so agent code can be tested against either answer.
 */

const { WebSocketServer } = require('ws');

// Observed against ESPN. Changing any of these means new evidence.
const PROVEN = {
  frameTerminator: '\n',          // §6.0 — unterminated frames are discarded
  answersPing: true,              // PONG is the only write-path proof
  errorFrames: true,              // §2.4 — rejections are explicit
  assignRequiresPause: true,      // "cannot be executed while the draft is in the current state"
  undoRequiresPause: true,
  pauseResetsClock: true,         // §6.6 — resume restores the FULL clock
  autodraftLatchesAfterMiss: true,
  oneSessionPerTeam: true,        // §6.4
  queueSurvivesReconnect: true,   // server-side per-team state
  pruneDraftedFromQueue: false,   // stored verbatim...
  autosuggestSkipsUnavailable: true, // ...but skipped on read and on consumption
  dropsInvalidQueueIds: true,     // §6.7
  idleDropAfterMs: 66000,         // §6.5 — silent clients are dropped
  rosterSlotIndexInSelected: true, // §6.7 — third field is a 1..16 roster index
};

// Genuinely unknown. Defaults are guesses; verify.js runs both ways.
const HYPOTHESES = {
  roundStrategyBindsAutopick: true,
  roundIdIndexing: 0,               // 0 => roundId 0 is draft round 1
  livePreferredOverPreDraft: true,  // OQ-DRAFT-14
  fallThroughWhenExhausted: true,   // OQ-DRAFT-04
  exclusionsBlockManualSelect: false,
  positionStrategyBindsManual: false,
  assignSelfAllowed: false,
};

// Fault injection — reproduces failures that actually happened.
const FAULTS = {
  goWriteDeadAfterMs: null,   // open, broadcasting, silently discarding our writes
  requireTerminator: true,
  refuseJoinUntil: null,      // epoch ms; 500 before the room opens
  refuseJoinAfterComplete: true, // 403 once the draft is done
};

const ERR = {
  outOfTurn: (me, cur) =>
    `Invalid+selection+team+%28${me}%29%3B+team+${cur}+is+currently+on+the+clock.`,
  invalidSelection: 'Invalid+Selection.',
  wrongState: 'This+command+cannot+be+executed+while+the+draft+is+in+the+current+state.',
  badArgs: 'Invalid+arguments+for+command.',
};

const POSITION_ID = { QB: 1, RB: 2, WR: 3, TE: 4, K: 5, DST: 16 };

class MockDraft {
  constructor({ teams = 4, rounds = 16, pickMs = 12000, pool = [], preDraft = {}, hypotheses = {} }) {
    this.teams = teams;
    this.rounds = rounds;
    this.pickMs = pickMs;
    this.pool = pool.slice();
    this.byId = new Map(pool.map((p) => [p.id, p]));
    this.available = new Set(pool.map((p) => p.id));
    this.picks = [];
    this.queues = new Map();
    this.autodraft = new Map();
    this.sockets = new Map();
    this.lastSeen = new Map();
    this.rosterCount = new Map();     // teamId -> picks made, for the slot index
    this.paused = false;
    this.turnDeadline = 0;
    this.order = this._snake();
    this.idx = 0;
    this.h = { ...HYPOTHESES, ...hypotheses };
    // Per-team pre-draft strategy, keyed by teamId.
    this.preDraft = preDraft;
    this.bots = null;
    this.startedAt = null;
  }

  _snake() {
    const order = [];
    for (let r = 0; r < this.rounds; r += 1) {
      const row = [...Array(this.teams).keys()].map((i) => i + 1);
      order.push(...(r % 2 ? row.reverse() : row));
    }
    return order;
  }

  // ---- io ----------------------------------------------------------------

  frame(msg) { return msg + PROVEN.frameTerminator; }

  broadcast(msg) {
    for (const ws of this.sockets.values()) {
      if (ws.readyState === 1) ws.send(this.frame(msg));
    }
  }

  send(teamId, msg) {
    const ws = this.sockets.get(teamId);
    if (ws && ws.readyState === 1) ws.send(this.frame(msg));
  }

  error(ws, message) {
    if (PROVEN.errorFrames && ws?.readyState === 1) ws.send(this.frame(`ERROR 1 ${message}`));
  }

  // ---- lifecycle ---------------------------------------------------------

  start() {
    this.startedAt = Date.now();
    this.broadcast('STATE 1');
    this.nextTurn();
    this.clockTimer = setInterval(() => this.tick(), 1000);
    this.idleTimer = setInterval(() => this.reapIdle(), 2000);
  }

  tick() {
    if (this.idx >= this.order.length) return;
    if (this.paused) return;
    const remaining = Math.max(0, this.turnDeadline - Date.now());
    this.broadcast(`CLOCK ${this.picks.length} ${remaining} ${this.current()}`);
  }

  /** Observed: silent clients are dropped after roughly a minute. */
  reapIdle() {
    if (!PROVEN.idleDropAfterMs) return;
    for (const [teamId, ws] of [...this.sockets]) {
      const last = this.lastSeen.get(teamId) ?? 0;
      if (Date.now() - last > PROVEN.idleDropAfterMs) {
        try { ws.close(1006); } catch { /* gone */ }
        this.sockets.delete(teamId);
      }
    }
  }

  current() { return this.order[this.idx]; }

  round() { return Math.floor(this.idx / this.teams) + 1; }

  nextTurn() {
    if (this.idx >= this.order.length) return this.finish();
    const team = this.current();
    this.turnDeadline = Date.now() + this.pickMs;
    this.broadcast(`SELECTING ${team} ${this.pickMs}`);
    this.pushSuggest(team);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.expire(team), this.pickMs);
    this.maybeBot(team);
  }

  /**
   * Opponents.
   *
   * Without these a draft only advances when somebody's clock expires, which
   * makes a 16-round draft take four hours and latches every unattended team
   * into autopick after round one. Real opponents pick at human speed, so the
   * default models that: a delay drawn from a range, then a pick from the top
   * of the board with a little noise so it is not perfectly predictable.
   *
   * Teams with a connected client are left alone — that seat is being driven.
   */
  maybeBot(team) {
    if (!this.bots?.enabled) return;
    if (this.sockets.has(team)) return;
    const { minDelayMs = 1500, maxDelayMs = 6000, noise = 3 } = this.bots;
    const delay = minDelayMs + Math.random() * Math.max(0, maxDelayMs - minDelayMs);
    setTimeout(() => {
      if (this.paused || this.current() !== team || this.idx >= this.order.length) return;
      const candidates = [];
      for (const p of this.pool) {
        if (this.eligible(team, p.id)) candidates.push(p.id);
        if (candidates.length > noise) break;
      }
      const pick = candidates[Math.floor(Math.random() * candidates.length)];
      if (pick != null) this.commit(team, pick, null, 0);
    }, Math.min(delay, this.pickMs - 500));
  }

  finish() {
    clearInterval(this.clockTimer);
    clearInterval(this.idleTimer);
    this.complete = true;
    this.broadcast('STATE 2');
  }

  // ---- autopick selection ------------------------------------------------

  strategyFor(teamId) { return this.preDraft[teamId] || {}; }

  /** The position roundStrategy requires this round, or null. */
  requiredPosition(teamId) {
    if (!this.h.roundStrategyBindsAutopick) return null;
    const rs = this.strategyFor(teamId).roundStrategy || [];
    const wanted = this.round() - (this.h.roundIdIndexing === 0 ? 1 : 0);
    const rule = rs.find((r) => r.roundId === wanted);
    if (!rule) return null;
    const ids = rule.positionIds || [];
    if (!ids.length || ids[0] === -1) return null;
    return ids[0];
  }

  eligible(teamId, playerId) {
    if (!this.available.has(playerId)) return false;
    const excluded = this.strategyFor(teamId).excludedPlayerIds || [];
    if (excluded.includes(playerId)) return false;
    const need = this.requiredPosition(teamId);
    if (need != null) {
      const p = this.byId.get(playerId);
      if (!p || POSITION_ID[p.pos] !== need) return false;
    }
    return true;
  }

  /** First eligible entry of the live queue. */
  fromLiveQueue(teamId) {
    const q = this.queues.get(teamId) || [];
    for (const id of q) {
      if (PROVEN.autosuggestSkipsUnavailable && !this.eligible(teamId, id)) continue;
      return id;
    }
    return null;
  }

  fromPreDraftList(teamId) {
    const list = this.strategyFor(teamId).draftList || [];
    for (const id of list) {
      if (!this.eligible(teamId, id)) continue;
      return id;
    }
    return null;
  }

  bestAvailable(teamId) {
    for (const p of this.pool) if (this.eligible(teamId, p.id)) return p.id;
    return null;
  }

  /** What autopick would take, in precedence order. */
  autopickChoice(teamId) {
    const live = this.fromLiveQueue(teamId);
    const pre = this.fromPreDraftList(teamId);
    if (this.h.livePreferredOverPreDraft) {
      if (live != null) return live;
      if (pre != null) return pre;
    } else {
      if (pre != null) return pre;
      if (live != null) return live;
    }
    return this.h.fallThroughWhenExhausted ? this.bestAvailable(teamId) : null;
  }

  pushSuggest(teamId) {
    const id = this.autopickChoice(teamId);
    if (id != null) this.send(teamId, `AUTOSUGGEST ${id}`);
  }

  expire(team) {
    if (this.paused) return;
    if (PROVEN.autodraftLatchesAfterMiss && !this.autodraft.get(team)) {
      this.autodraft.set(team, true);
      this.broadcast(`AUTODRAFT ${team} true`);
    }
    // autoDraftTypeId distinguishes how a pick was made (§4.2): a queue-derived
    // autopick records 2, one from the rankings records 3.
    const fromQueue = this.fromLiveQueue(team) ?? this.fromPreDraftList(team);
    const pick = this.autopickChoice(team);
    if (pick != null) this.commit(team, pick, null, pick === fromQueue ? 2 : 3);
    else { this.idx += 1; setTimeout(() => this.nextTurn(), 300); }
  }

  // ---- committing --------------------------------------------------------

  /**
   * The third field of SELECTED is a per-team roster slot index 1..16 under the
   * default lineup layout, not a lineupSlotId (§6.7).
   */
  rosterSlotIndex(teamId) {
    const n = (this.rosterCount.get(teamId) || 0) + 1;
    this.rosterCount.set(teamId, n);
    return n;
  }

  commit(team, playerId, swid, auto = 0) {
    if (!this.available.has(playerId)) return { ok: false, reason: 'unavailable' };
    if (this.current() !== team) return { ok: false, reason: 'out-of-turn' };
    this.available.delete(playerId);
    const slot = PROVEN.rosterSlotIndexInSelected
      ? this.rosterSlotIndex(team)
      : (this.byId.get(playerId)?.eligibleSlots?.[0] ?? 20);
    this.picks.push({ overall: this.picks.length + 1, team, playerId, slot, auto });
    clearTimeout(this.timer);
    this.broadcast(`SELECTED ${team} ${playerId} ${slot}${swid ? ` ${swid}` : ''}`);
    // Observed: the server prunes the consumed player from every queue.
    for (const [t, q] of this.queues) this.queues.set(t, q.filter((id) => id !== playerId));
    this.idx += 1;
    setTimeout(() => {
      this.nextTurn();
      if (this.autodraft.get(this.current())) setTimeout(() => this.expire(this.current()), 200);
    }, 400);
    return { ok: true };
  }

  // ---- verbs -------------------------------------------------------------

  handle(teamId, rawFrame, ws) {
    // The exact fault that cost a live draft: connected, broadcasting, deaf.
    if (FAULTS.requireTerminator && !rawFrame.endsWith(PROVEN.frameTerminator)) return;
    if (this.writeDeadFrom && Date.now() >= this.writeDeadFrom) return;
    this.lastSeen.set(teamId, Date.now());

    const raw = rawFrame.trim();
    const [verb, ...args] = raw.split(' ');

    switch (verb) {
      case 'PING':
        if (PROVEN.answersPing) ws.send(this.frame(`PONG ${args[0]}`));
        return;

      case 'DRAFT_LIST': {
        const ids = args.map(Number).filter(Number.isFinite);
        const kept = PROVEN.dropsInvalidQueueIds ? ids.filter((id) => this.byId.has(id)) : ids;
        this.queues.set(teamId, kept);
        ws.send(this.frame(`DRAFT_LIST ${kept.join(' ')}`.trim()));
        this.pushSuggest(teamId);
        return;
      }

      case 'SELECT': {
        const id = Number(args[0]);
        if (!Number.isFinite(id)) return this.error(ws, ERR.badArgs);
        if (this.current() !== teamId) return this.error(ws, ERR.outOfTurn(teamId, this.current()));
        if (!this.available.has(id)) return this.error(ws, ERR.invalidSelection);
        const excluded = this.strategyFor(teamId).excludedPlayerIds || [];
        if (this.h.exclusionsBlockManualSelect && excluded.includes(id)) {
          return this.error(ws, ERR.invalidSelection);
        }
        if (this.h.positionStrategyBindsManual && this.violatesPositionCap(teamId, id)) {
          return this.error(ws, ERR.invalidSelection);
        }
        this.commit(teamId, id, '{MOCK-SWID}');
        return;
      }

      case 'ASSIGN': {
        if (PROVEN.assignRequiresPause && !this.paused) return this.error(ws, ERR.wrongState);
        const team = Number(args[0]);
        const id = Number(args[1]);
        if (!Number.isFinite(team) || !Number.isFinite(id)) return this.error(ws, ERR.badArgs);
        if (team === teamId && !this.h.assignSelfAllowed) return this.error(ws, ERR.wrongState);
        // A commissioner assignment records autoDraftTypeId 6.
        const res = this.commit(team, id, null, 6);
        if (!res.ok) this.error(ws, ERR.invalidSelection);
        return;
      }

      case 'AUTODRAFT': {
        // Affects only the sending team — the verb carries no teamId.
        const on = /true|1/i.test(args[0]);
        this.autodraft.set(teamId, on);
        this.broadcast(`AUTODRAFT ${teamId} ${on}`);
        if (on && this.current() === teamId) setTimeout(() => this.expire(teamId), 300);
        return;
      }

      case 'PAUSE': {
        const on = args[0] === '1';
        if (on && !this.paused) {
          this.paused = true;
          clearTimeout(this.timer);
          this.broadcast('STATE 3');
        } else if (!on && this.paused) {
          this.paused = false;
          // Observed: resume restores the FULL clock rather than the remainder.
          const restored = PROVEN.pauseResetsClock ? this.pickMs : (this.remainingAtPause ?? this.pickMs);
          this.turnDeadline = Date.now() + restored;
          this.timer = setTimeout(() => this.expire(this.current()), restored);
          this.broadcast('STATE 1');
          this.broadcast(`CLOCK ${this.picks.length} ${restored} ${this.current()}`);
        }
        return;
      }

      case 'UNDO': {
        if (PROVEN.undoRequiresPause && !this.paused) return this.error(ws, ERR.wrongState);
        const last = this.picks.pop();
        if (!last) return this.error(ws, ERR.badArgs);
        this.available.add(last.playerId);
        this.rosterCount.set(last.team, Math.max(0, (this.rosterCount.get(last.team) || 1) - 1));
        this.idx = Math.max(0, this.idx - 1);
        this.broadcast(`UNDONE ${last.overall}`);
        this.nextTurn();
        return;
      }

      case 'SET': {
        if (args[0] === '3') {
          const ms = Number(args[1]);
          if (!Number.isFinite(ms)) return this.error(ws, ERR.badArgs);
          this.pickMs = ms;
          this.broadcast(`SET 3 ${this.pickMs}`);
        } else {
          this.broadcast(`SET ${args.join(' ')}`);
        }
        return;
      }

      default:
        this.error(ws, ERR.badArgs);
    }
  }

  violatesPositionCap(teamId, playerId) {
    const caps = this.strategyFor(teamId).positionStrategy || [];
    const p = this.byId.get(playerId);
    if (!p) return false;
    const cap = caps.find((c) => c.positionId === POSITION_ID[p.pos]);
    if (!cap || cap.maximum == null) return false;
    const held = this.picks.filter(
      (x) => x.team === teamId && this.byId.get(x.playerId)?.pos === p.pos,
    ).length;
    return held >= cap.maximum;
  }
}

/**
 * Start the simulator.
 *
 * `pickMs` defaults to ESPN's own 90 seconds. A shorter clock is convenient but
 * not faithful — it silently changes agent behaviour, because a pick clock
 * below the safety margin makes any sane controller pick instantly.
 */
async function start({
  port = 0, restPort = 0, teams = 4, rounds = 16, pickMs = 90000, pool,
  preDraft = {}, hypotheses = {}, faults = {}, bots = { enabled: true },
  leagueId = '999000111', season = '2026',
  draftDate = null, availableDate = null,
  withRest = true,
}) {
  Object.assign(FAULTS, faults);
  const draft = new MockDraft({ teams, rounds, pickMs, pool, preDraft, hypotheses });
  draft.draftSecurity = -726118791;
  draft.bots = bots;

  // Snake drafts open the room an hour early, and that is when draftStrategy
  // locks — the constraint most likely to surprise agent code.
  const now = Date.now();
  const cfg = {
    leagueId, season, teams, rounds,
    draftDate: draftDate ?? now + 3600000,
    availableDate: availableDate ?? now,
  };

  let rest = null;
  if (withRest) {
    const { createRestServer } = require('./rest');
    rest = createRestServer(draft, cfg);
    await new Promise((r) => rest.listen(restPort, r));
  }

  const wss = new WebSocketServer({ port });

  wss.on('connection', (ws, req) => {
    const url = new URL(req.url, 'http://localhost');
    const teamId = Number(url.searchParams.get('3') || 1);

    // The room does not exist before availableDate, and is gone once the draft
    // has finished. Observed as 500 and 403 respectively.
    if (Date.now() < cfg.availableDate) { try { ws.close(1011); } catch { /* gone */ } return; }
    if (draft.complete && FAULTS.refuseJoinAfterComplete) { try { ws.close(1008); } catch { /* gone */ } return; }

    if (PROVEN.oneSessionPerTeam && draft.sockets.has(teamId)) {
      const old = draft.sockets.get(teamId);
      try { old.send(draft.frame(`LEFT ${teamId} {MOCK-SWID} 1`)); old.close(1006); } catch { /* gone */ }
    }
    draft.sockets.set(teamId, ws);
    draft.lastSeen.set(teamId, Date.now());
    if (FAULTS.goWriteDeadAfterMs != null) {
      draft.writeDeadFrom = Date.now() + FAULTS.goWriteDeadAfterMs;
    }

    ws.send(draft.frame(`INIT ${Buffer.from('mock-init-blob').toString('base64')}`));
    ws.send(draft.frame(`TOKEN ${url.searchParams.get('5') || 'mock'}`));
    ws.send(draft.frame(`JOINED ${teamId} {MOCK-SWID}`));
    ws.send(draft.frame(`STATE ${draft.complete ? 2 : draft.paused ? 3 : 1}`));
    draft.pushSuggest(teamId);
    if (draft.idx < draft.order.length && draft.timer) {
      ws.send(draft.frame(`SELECTING ${draft.current()} ${Math.max(0, draft.turnDeadline - Date.now())}`));
    }

    ws.on('message', (data) => {
      try { draft.handle(teamId, String(data), ws); } catch (err) { console.error('mock error', err); }
    });
    ws.on('close', () => { if (draft.sockets.get(teamId) === ws) draft.sockets.delete(teamId); });
  });

  await new Promise((resolve) => wss.on('listening', resolve));
  return {
    wss, draft, rest, cfg,
    port: wss.address().port,
    restPort: rest ? rest.address().port : null,
    restBase: rest ? `http://127.0.0.1:${rest.address().port}` : null,
    stop() {
      try { clearInterval(draft.clockTimer); clearInterval(draft.idleTimer); clearTimeout(draft.timer); } catch { /* not started */ }
      try { wss.close(); } catch { /* already closed */ }
      try { rest?.close(); } catch { /* already closed */ }
    },
  };
}

module.exports = { start, MockDraft, PROVEN, HYPOTHESES, FAULTS, ERR };
