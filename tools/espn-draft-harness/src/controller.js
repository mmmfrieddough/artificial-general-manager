'use strict';
/**
 * The safety controller.
 *
 * Its only job is that the draft never ends up in a state we did not choose.
 * Two failure modes are irreversible enough to design around:
 *
 *   1. A missed pick flips autopick ON for that team for the rest of the draft.
 *      For our own team we can send `AUTODRAFT false`; for another team the
 *      client verb carries no teamId, so there is no known way to undo it from
 *      our socket. Letting another team's clock expire is therefore treated as
 *      a hard error to prevent, not a recoverable one.
 *   2. An experiment that holds our pick and then throws would silently become
 *      case 1. Holds are therefore leases with deadlines, not flags.
 *
 * The controller always outranks the experiment scheduler.
 */

const players = require('./players');

// Enough roster shape to avoid nonsense picks and any server-side roster
// rejection, without pretending to be a drafting strategy.
const TARGETS = { QB: 2, RB: 5, WR: 5, TE: 2, K: 1, DST: 1 };
const LATE_ONLY = new Set(['K', 'DST']);

class Controller {
  constructor({ client, state, cfg, log }) {
    this.client = client;
    this.state = state;
    this.cfg = cfg;
    this.log = log;

    this.hold = null;              // {until, reason, turnKey}
    this.allowExpiryTurn = null;   // turnKey we have deliberately chosen to miss
    this.handled = new Set();      // turnKeys we have already acted on
    this.assignNeedsPause = null;  // learned: does ASSIGN require a pause?
    this.intendedAutodraft = false;
    this.events = [];              // notable controller actions, for the report
    this.pickAttempts = new Map(); // turnKey -> [playerId...]

    // Set by the runner. Returns true while the experiment scheduler still
    // wants the current clock window — the controller acts promptly otherwise
    // rather than burning a clock nobody is using.
    this.workPending = () => false;
  }

  get turnKey() {
    const c = this.state.onClock;
    return c ? `${this.state.picks.length}:${c.teamId}` : null;
  }

  note(kind, detail) {
    const e = { at: new Date().toISOString(), kind, ...detail };
    this.events.push(e);
    this.log.sys(`controller: ${kind} ${JSON.stringify(detail)}`);
  }

  // ---- holds -------------------------------------------------------------

  /** Lease our current pick to an experiment. Expires on its own. */
  holdPick(reason, ms) {
    this.hold = { until: Date.now() + ms, reason, turnKey: this.turnKey };
    return () => this.releasePick(reason);
  }

  releasePick(reason) {
    if (this.hold && (!reason || this.hold.reason === reason)) this.hold = null;
  }

  holdActive() {
    if (!this.hold) return false;
    if (Date.now() > this.hold.until) {
      this.note('hold-expired', { reason: this.hold.reason });
      this.hold = null;
      return false;
    }
    // A hold only covers the turn it was taken for.
    if (this.hold.turnKey && this.turnKey && this.hold.turnKey !== this.turnKey) {
      this.hold = null;
      return false;
    }
    return true;
  }

  /** Deliberately miss the current pick — the caller owns the consequences. */
  allowExpiry() {
    this.allowExpiryTurn = this.turnKey;
    this.note('expiry-allowed', { turnKey: this.allowExpiryTurn });
  }

  // ---- picking -----------------------------------------------------------

  /** Best available that fits our roster shape and the round. */
  choosePlayer(teamId = this.state.myTeam, { skip = new Set() } = {}) {
    const roster = this.state.roster(teamId);
    const round = this.state.round || 1;
    const totalRounds = this.cfg.rounds || 16;
    const lateOk = round >= totalRounds - 2;

    for (const p of players.load().ordered) {
      if (this.state.drafted.has(p.id)) continue;
      if (skip.has(p.id)) continue;
      if (p.rank == null && p.proj == null) continue;
      if (LATE_ONLY.has(p.pos) && !lateOk) continue;
      const target = TARGETS[p.pos];
      if (target != null && (roster[p.pos] || 0) >= target) continue;
      return p;
    }
    // Roster shape exhausted — take the best remaining ranked player.
    return players.bestAvailable(new Set([...this.state.drafted, ...skip]));
  }

  /**
   * Make our pick and confirm it landed. Retries with the next player when the
   * server stays silent, which is the only signal a rejection produces — no
   * error frame for a rejected SELECT has ever been observed.
   */
  /**
   * Never send a pick into a socket that cannot write. Sending anyway is what
   * lost a draft: eight SELECTs went out during a 90-second turn on a socket
   * that was open, receiving, and completely deaf.
   */
  async ensureWritable(budgetMs = 20000) {
    if (this.client.canWrite()) return true;
    this.note('write-path-unhealthy', { action: 'probing before writing' });
    if ((await this.client.probeWritePath()).ok) return true;

    this.note('write-path-rebuild', { action: 'dropping socket to force a fresh session' });
    const gen = this.client.generation;
    this.client.dropForTest();
    const deadline = Date.now() + budgetMs;
    while (Date.now() < deadline) {
      if (this.client.generation > gen && this.client.canWrite()) {
        this.note('write-path-restored', { generation: this.client.generation });
        return true;
      }
      await new Promise((r) => setTimeout(r, 250));
    }
    this.note('write-path-unrecoverable', { budgetMs });
    return false;
  }

  async makePick({ playerId = null, reason = 'safety', attempts = 3 } = {}) {
    const turnKey = this.turnKey;
    const remaining = this.state.remainingMs() ?? 0;
    await this.ensureWritable(Math.max(5000, Math.min(remaining - 5000, 20000)));
    const tried = this.pickAttempts.get(turnKey) || [];
    for (let i = 0; i < attempts; i += 1) {
      const skip = new Set(tried);
      const pick = playerId && i === 0 ? players.get(playerId) : this.choosePlayer(this.state.myTeam, { skip });
      const id = playerId && i === 0 ? playerId : pick?.id;
      if (id == null) return { ok: false, reason: 'no candidate' };

      tried.push(id);
      this.pickAttempts.set(turnKey, tried);

      // A pick that lands echoes well inside a second, so a long wait here only
      // burns clock we may need for the retry.
      const landed = this.client.expect(
        (f) => f.verb === 'SELECTED' && Number(f.args[1]) === Number(id),
        2500,
      );
      const sentAt = Date.now();
      this.client.send(`SELECT ${id}`);
      const frame = await landed;
      if (frame) {
        this.note('pick', { reason, playerId: id, name: players.name(id), latencyMs: frame.at - sentAt });
        return { ok: true, playerId: id, latencyMs: frame.at - sentAt };
      }
      // Silence is the only rejection this protocol has, and by far its most
      // likely cause is that the player is already gone — the live board can
      // only be as complete as the frames we have seen, and a reconnect starts
      // from a partially decoded INIT. Assume he is drafted so the retry moves
      // on instead of hammering the same unavailable id.
      this.state.drafted.add(id);
      this.note('pick-no-ack', {
        reason, playerId: id, name: players.name(id), attempt: i + 1,
        assumedUnavailable: true,
      });
      if (!this.state.isMyTurn) return { ok: false, reason: 'turn passed' };
    }
    return { ok: false, reason: 'all attempts unacknowledged' };
  }

  /**
   * Pick on another team's behalf. ASSIGN is a commissioner verb; whether it
   * needs the draft paused is unverified, so the first use tries it directly
   * and falls back to pause/assign/resume, remembering which worked.
   */
  async assignOther(teamId, playerId = null) {
    const pick = playerId ? players.get(playerId) : this.choosePlayer(teamId);
    const id = playerId ?? pick?.id;
    if (id == null) return { ok: false, reason: 'no candidate' };

    const landed = () => this.client.expect(
      (f) => f.verb === 'SELECTED' && Number(f.args[1]) === Number(id),
      4000,
    );

    if (this.assignNeedsPause !== true) {
      const p = landed();
      this.client.send(`ASSIGN ${teamId} ${id}`);
      if (await p) {
        if (this.assignNeedsPause === null) {
          this.assignNeedsPause = false;
          this.note('assign-mode', { needsPause: false });
        }
        this.note('assign', { teamId, playerId: id, name: players.name(id), paused: false });
        return { ok: true, playerId: id, paused: false };
      }
      this.note('assign-no-ack-unpaused', { teamId, playerId: id });
    }

    if (!this.cfg.lm) return { ok: false, reason: 'ASSIGN unacknowledged and not commissioner' };

    this.client.send('PAUSE 1');
    await this.client.expect((f) => f.verb === 'STATE', 3000);
    const p2 = landed();
    this.client.send(`ASSIGN ${teamId} ${id}`);
    const ok = await p2;
    this.client.send('PAUSE 0');
    await this.client.expect((f) => f.verb === 'STATE', 3000);

    if (ok) {
      if (this.assignNeedsPause === null || this.assignNeedsPause === false) {
        this.assignNeedsPause = true;
        this.note('assign-mode', { needsPause: true });
      }
      this.note('assign', { teamId, playerId: id, name: players.name(id), paused: true });
      return { ok: true, playerId: id, paused: true };
    }
    return { ok: false, reason: 'ASSIGN unacknowledged in both modes' };
  }

  // ---- autodraft watchdog ------------------------------------------------

  async setAutodraft(on) {
    this.intendedAutodraft = on;
    const echo = this.client.expect((f) => f.verb === 'AUTODRAFT', 4000);
    this.client.send(`AUTODRAFT ${on}`);
    const frame = await echo;
    // ESPN does not echo this verb — measured live, `AUTODRAFT false` produced
    // no frame while `AUTODRAFT 1 true` arrives unprompted from the server. So
    // the write is recorded optimistically; a later server frame is the only
    // thing that can contradict it.
    this.state.autodraft.set(this.state.myTeam, on);
    this.note('autodraft-set', { on, echoed: frame?.raw ?? null });
    return frame;
  }

  /**
   * Our own autopick flipping on without us asking is always a bug to undo.
   *
   * With no echo to confirm the fix, this must be rate limited and bounded:
   * an unconditional retry loop against an unacknowledged write is an infinite
   * loop, which is exactly what it did on its first live run.
   */
  async reconcileAutodraft() {
    const mine = this.state.autodraft.get(this.state.myTeam);
    if (mine !== true || this.intendedAutodraft !== false) return false;

    const now = Date.now();
    if (this.autodraftFixAt && now - this.autodraftFixAt < 15000) return false;
    if ((this.autodraftFixes || 0) >= 5) {
      if (!this.autodraftGaveUp) {
        this.autodraftGaveUp = true;
        this.note('autodraft-unrecoverable', {
          team: this.state.myTeam,
          attempts: this.autodraftFixes,
          detail: 'AUTODRAFT false sent repeatedly with no acknowledgement and the flag still reported on',
        });
      }
      return false;
    }

    this.autodraftFixAt = now;
    this.autodraftFixes = (this.autodraftFixes || 0) + 1;
    this.note('autodraft-unexpected', {
      team: this.state.myTeam, action: 'turning off', attempt: this.autodraftFixes,
    });
    await this.setAutodraft(false);
    return true;
  }

  // ---- the tick ----------------------------------------------------------

  async tick() {
    const state = this.state;
    if (state.complete) return;
    if (!this.client.connected) return;

    await this.reconcileAutodraft().catch(() => {});

    const clock = state.onClock;
    if (!clock) return;
    const key = this.turnKey;
    const remaining = state.remainingMs();
    if (remaining == null || state.paused) return;

    const mine = clock.teamId === state.myTeam;
    const margin = mine ? this.cfg.ourSafetyMs : this.cfg.otherSafetyMs;

    if (this.handled.has(key)) return;

    // Clock time is only worth keeping while something is using it.
    const busy = (() => { try { return this.workPending(); } catch { return false; } })();
    const prompt = this.cfg.promptPicks && !busy;

    if (mine) {
      if (this.allowExpiryTurn === key) return;      // deliberate miss
      if (this.holdActive()) {
        // An experiment owns this pick, but never past the safety margin.
        if (remaining > margin) return;
        this.note('hold-preempted', { reason: this.hold?.reason, remainingMs: remaining });
        this.hold = null;
      }
      if (remaining > margin && !prompt) return;
      this.handled.add(key);
      await this.makePick({ reason: remaining > margin ? 'prompt' : 'safety-margin' });
      return;
    }

    if (!this.cfg.driveOthers) return;
    // Other teams: act early. Their expiry is unrecoverable, and ASSIGN may
    // need a pause round trip, which costs seconds we cannot get back.
    if (remaining > margin && !prompt) return;
    this.handled.add(key);
    const res = await this.assignOther(clock.teamId);
    if (!res.ok) {
      this.note('assign-failed', { teamId: clock.teamId, reason: res.reason, remainingMs: state.remainingMs() });
    }
  }
}

module.exports = { Controller, TARGETS };
