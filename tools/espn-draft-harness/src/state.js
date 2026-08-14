'use strict';
/**
 * Draft state, derived entirely from socket frames.
 *
 * REST cannot be used for this: `mDraftDetail` reports nothing during a live
 * draft and the whole result at completion (§4.1), so the socket is the only
 * live source and this object is the only view of the board.
 */

const players = require('./players');

const STATUS = { 1: 'running', 2: 'complete', 3: 'paused' };

class DraftState {
  constructor(cfg) {
    this.cfg = cfg;
    this.myTeam = Number(cfg.teamId);
    this.status = null;
    this.statusRaw = null;

    this.picks = [];                 // {overall, teamId, playerId, slot, swid, at}
    this.drafted = new Set();
    this.rosters = new Map();        // teamId -> {QB:n, RB:n, ...}
    this.autodraft = new Map();      // teamId -> bool (only what the wire told us)

    this.onClock = null;             // {teamId, deadlineAt, totalMs, since, frozenMs}
    this.lastClockFrame = null;
    this.clockArg0 = new Set();      // undecoded first CLOCK field, collected for analysis

    this.autosuggest = null;
    this.autosuggestHistory = [];
    this.queue = [];                 // what we last asked for
    this.queueEcho = null;           // what the server last echoed
    this.queueEchoAt = 0;

    this.turnLog = [];               // timing analysis of every turn boundary
    this.lastSelectedAt = 0;
    this.teamsSeen = new Set();
  }

  get paused() { return this.status === 'paused'; }
  get complete() { return this.status === 'complete'; }
  get isMyTurn() { return this.onClock?.teamId === this.myTeam; }
  get round() {
    const n = this.cfg.teamCount || 0;
    return n ? Math.floor(this.picks.length / n) + 1 : null;
  }

  /** Milliseconds left for whoever is on the clock, or null. */
  remainingMs() {
    if (!this.onClock) return null;
    if (this.paused) return this.onClock.frozenMs ?? null;
    return Math.max(0, this.onClock.deadlineAt - Date.now());
  }

  roster(teamId) {
    if (!this.rosters.has(teamId)) this.rosters.set(teamId, {});
    return this.rosters.get(teamId);
  }

  apply(frame) {
    const { verb, args } = frame;
    switch (verb) {
      case 'INIT':
        // Kept for OQ-DRAFT-13: the blob is the only mid-draft state source,
        // and solving its layout needs samples paired with a known board.
        this.lastInit = frame;
        this.initHistory = this.initHistory || [];
        this.initHistory.push({ at: Date.now(), afterPicks: this.picks.length, blob: args[0] });
        break;

      case 'STATE': {
        this.statusRaw = args[0];
        this.status = STATUS[Number(args[0])] || `unknown(${args[0]})`;
        if (this.status === 'paused' && this.onClock) {
          this.onClock.frozenMs = Math.max(0, this.onClock.deadlineAt - Date.now());
        } else if (this.status === 'running' && this.onClock?.frozenMs != null) {
          // Resume from where the clock stopped unless a SELECTING says otherwise.
          this.onClock.deadlineAt = Date.now() + this.onClock.frozenMs;
          this.onClock.frozenMs = null;
        }
        break;
      }

      case 'SELECTING': {
        const teamId = Number(args[0]);
        const ms = Number(args[1]);
        const now = Date.now();
        this.teamsSeen.add(teamId);
        this.turnLog.push({
          teamId,
          at: now,
          gapFromLastSelectedMs: this.lastSelectedAt ? now - this.lastSelectedAt : null,
          totalMs: ms,
          overallAfter: this.picks.length,
        });
        this.onClock = { teamId, deadlineAt: now + ms, totalMs: ms, since: now, frozenMs: null };
        break;
      }

      case 'CLOCK': {
        // CLOCK <arg0> <msRemaining> <teamId> — arg0 is not yet decoded, so it
        // is collected rather than interpreted.
        const ms = Number(args[1]);
        const teamId = Number(args[2]);
        this.clockArg0.add(args[0]);
        this.lastClockFrame = frame;
        if (Number.isFinite(ms) && Number.isFinite(teamId)) {
          this.teamsSeen.add(teamId);
          if (!this.onClock || this.onClock.teamId !== teamId) {
            this.onClock = { teamId, deadlineAt: Date.now() + ms, totalMs: ms, since: Date.now(), frozenMs: null };
          } else {
            this.onClock.deadlineAt = Date.now() + ms;
          }
        }
        break;
      }

      case 'SELECTED': {
        const teamId = Number(args[0]);
        const playerId = Number(args[1]);
        const slot = args[2] != null ? Number(args[2]) : null;
        const swid = args[3] || null;
        const p = players.get(playerId);
        this.picks.push({
          overall: this.picks.length + 1,
          teamId, playerId, slot, swid,
          at: Date.now(),
          name: p?.name ?? null,
          pos: p?.pos ?? null,
          byHuman: Boolean(swid),
        });
        this.drafted.add(playerId);
        if (p) {
          const r = this.roster(teamId);
          r[p.pos] = (r[p.pos] || 0) + 1;
        }
        this.lastSelectedAt = Date.now();
        this.teamsSeen.add(teamId);
        // The queue is not pruned server-side (§6.4) — that is our job.
        this.queue = this.queue.filter((id) => id !== playerId);
        this.onClock = null;
        break;
      }

      case 'AUTOSUGGEST': {
        const id = Number(args[0]);
        if (id !== this.autosuggest) {
          this.autosuggestHistory.push({ at: Date.now(), playerId: id, afterPicks: this.picks.length });
        }
        this.autosuggest = id;
        break;
      }

      case 'DRAFT_LIST': {
        this.queueEcho = args.map(Number).filter((n) => Number.isFinite(n));
        this.queueEchoAt = Date.now();
        break;
      }

      case 'AUTODRAFT': {
        // Observed as `AUTODRAFT <teamId> <bool>`; a single-arg form would be
        // about us, so handle both rather than assuming.
        if (args.length >= 2) {
          this.autodraft.set(Number(args[0]), /true|1/i.test(args[1]));
        } else if (args.length === 1) {
          this.autodraft.set(this.myTeam, /true|1/i.test(args[0]));
        }
        break;
      }

      case 'UNDONE': {
        const undone = this.picks.pop();
        if (undone) {
          this.drafted.delete(undone.playerId);
          const p = players.get(undone.playerId);
          if (p) {
            const r = this.roster(undone.teamId);
            r[p.pos] = Math.max(0, (r[p.pos] || 0) - 1);
          }
        }
        break;
      }

      default:
        break;
    }
  }

  /** Compact one-line status for the console. */
  summary() {
    const rem = this.remainingMs();
    const clock = this.onClock
      ? `team ${this.onClock.teamId} ${rem == null ? '?' : (rem / 1000).toFixed(0)}s`
      : 'idle';
    return `[${this.status || '?'}] picks=${this.picks.length} clock=${clock} ` +
      `queue=${this.queue.length} suggest=${this.autosuggest ?? '-'}`;
  }
}

module.exports = { DraftState, STATUS };
