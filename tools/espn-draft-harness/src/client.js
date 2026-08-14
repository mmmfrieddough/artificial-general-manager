'use strict';
/**
 * Draft socket client.
 *
 * Owns the connection, the heartbeat, reconnection, and frame parsing. Knows
 * nothing about draft rules — it turns bytes into events and back.
 *
 * Two properties matter for everything built on top:
 *
 *   - Liveness is *proved*, not assumed. Every write experiment in this harness
 *     gates on a recent PING/PONG round trip, because the previous session
 *     nearly recorded two false negatives by writing to an already-evicted
 *     socket and reading the absent echo as a result (§OQ-DRAFT-11).
 *   - Eviction is expected. One session per team is enforced server-side
 *     (§6.6), so a `LEFT` frame is a normal event with a defined response, not
 *     an error.
 */

const EventEmitter = require('events');
const WebSocket = require('ws');
const { joinUrl, draftSecurity, httpVerbUrl } = require('./session');

// Sized against a 90-second pick clock: two missed beats must be noticed with
// enough time left to rebuild the socket and still make the pick.
const HEARTBEAT_MS = 6000;
// A connection held this long proves nobody is contesting the seat.
const STABLE_MS = 60000;
// Consecutive evictions before we stop reconnecting and say so.
const MAX_EVICTION_STREAK = 4;
const HEARTBEAT_TIMEOUT_MS = 4000;
const LIVENESS_WINDOW_MS = 45000;

class DraftClient extends EventEmitter {
  constructor(cfg, log) {
    super();
    this.cfg = cfg;               // {leagueId, teamId, season, swid, cookieHeader, security}
    this.log = log;
    this.ws = null;
    this.security = cfg.security;
    this.token = null;
    this.connected = false;
    this.closing = false;
    this.evicted = false;
    this.generation = 0;          // increments per successful connect
    this.attempt = 0;
    this.lastInboundAt = 0;
    this.lastPongAt = 0;
    this.lastPongRttMs = null;
    this.pendingPings = new Map();
    // Every frame the server sends is newline-terminated; assume ours must be
    // too until probeWritePath proves otherwise.
    this.terminator = '\n';
    this.writeHealthy = null;      // null = unknown, never assume true
    this.missedPongs = 0;
    this.reconnectOnEvict = cfg.reconnectOnEvict !== false;
    this.evictionCount = 0;
    // Consecutive evictions, deliberately NOT reset by a successful connect.
    // Two auto-reconnecting clients on one seat livelock: each connects, evicts
    // the other, is evicted in turn, and neither ever holds it. Measured on
    // August 2 as a dead-regular 5.4s cycle across six generations, because
    // `attempt` was zeroed on every open and the exponential backoff below
    // never engaged. Only a connection that survives STABLE_MS clears this.
    this.evictionStreak = 0;
    this.connectedAt = 0;
    this.stats = { framesIn: 0, framesOut: 0, connects: 0, closes: 0 };
    // expect()/collect() each attach a listener for their lifetime; several
    // legitimately overlap, so the default ceiling of 10 is not the signal it
    // is meant to be here.
    this.setMaxListeners(64);
  }

  // ---- connection --------------------------------------------------------

  async connect() {
    this.closing = false;
    if (this.security == null && !this.cfg.wsOverride) {
      this.security = await draftSecurity({ ...this.cfg, cookieHeader: this.cfg.cookieHeader });
    }
    const built = joinUrl({
      leagueId: this.cfg.leagueId,
      teamId: this.cfg.teamId,
      swid: this.cfg.swid ?? '{SELFTEST}',
      security: this.security ?? 0,
    });
    this.token = built.token;
    // The self-test points the same client at a local stand-in server, so the
    // transport is exercised rather than mocked out.
    const url = this.cfg.wsOverride
      ? built.url.replace(/^wss:\/\/fantasydraft\.espn\.com/, this.cfg.wsOverride)
      : built.url;

    await new Promise((resolve, reject) => {
      const ws = new WebSocket(url, {
        headers: this.cfg.wsOverride ? {} : {
          cookie: this.cfg.cookieHeader,
          origin: 'https://fantasy.espn.com',
          'user-agent':
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 ' +
            '(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
        },
        handshakeTimeout: 20000,
      });
      this.ws = ws;

      const onOpenError = (err) => reject(err);
      ws.once('error', onOpenError);

      ws.on('open', () => {
        ws.off('error', onOpenError);
        this.connected = true;
        this.evicted = false;
        this.generation += 1;
        this.attempt = 0;
        this.stats.connects += 1;
        this.connectedAt = Date.now();
        this.lastInboundAt = Date.now();
        this.log.sys(`socket open (generation ${this.generation}) team=${this.cfg.teamId}`);
        this.writeHealthy = null;
        this.missedPongs = 0;
        // Establish the write path before anything is allowed to depend on it.
        this.probeWritePath()
          .then(() => { this.emit('open', { generation: this.generation }); this._startHeartbeat(); })
          .catch(() => { this.emit('open', { generation: this.generation }); this._startHeartbeat(); });
        resolve();
      });

      ws.on('message', (data) => this._onMessage(String(data)));

      ws.on('close', (code, reason) => {
        this._stopHeartbeat();
        const wasConnected = this.connected;
        // A session we actually held is proof we are not in a contest.
        if (this.connectedAt && Date.now() - this.connectedAt >= STABLE_MS) {
          this.evictionStreak = 0;
        }
        this.connected = false;
        this.stats.closes += 1;
        this.log.sys(`socket close ${code} ${reason || ''}`.trim());
        this.emit('close', { code, reason: String(reason || '') });
        if (wasConnected && !this.closing) this._scheduleReconnect();
      });

      ws.on('error', (err) => {
        this.log.sys(`socket error ${err.message}`);
        this.emit('sockerror', err);
      });
    });
  }

  _scheduleReconnect() {
    if (this.closing) return;
    if (this.evicted && !this.reconnectOnEvict) {
      this.log.sys('evicted and reconnectOnEvict=false — staying down');
      return;
    }
    if (this.evictionStreak >= MAX_EVICTION_STREAK) {
      this.log.sys(
        `contested: evicted ${this.evictionStreak}x without holding the seat for ${STABLE_MS}ms — ` +
        'standing down. Another client owns this team; retrying only prolongs the livelock.',
      );
      this.emit('contested', { streak: this.evictionStreak });
      return;
    }
    this.attempt += 1;
    // Back off on the eviction streak, not on `attempt` — `attempt` is zeroed by
    // every successful open, so in a contest it is always 1 and the exponential
    // term below is always 2^0. That is the bug that produced the 5.4s metronome.
    const base = this.evicted ? 5000 : 1000;
    const exp = this.evicted ? this.evictionStreak : this.attempt - 1;
    const delay = Math.min(base * 2 ** Math.min(Math.max(exp, 0), 4), 30000);
    this.log.sys(`reconnect attempt ${this.attempt} in ${delay}ms`);
    setTimeout(() => {
      this.connect().catch((err) => {
        this.log.sys(`reconnect failed: ${err.message}`);
        this._scheduleReconnect();
      });
    }, delay);
  }

  close() {
    this.closing = true;
    this._stopHeartbeat();
    try { this.ws?.close(); } catch { /* already gone */ }
  }

  /** Force a disconnect without suppressing reconnection — used by experiments. */
  dropForTest() {
    try { this.ws?.terminate(); } catch { /* already gone */ }
  }

  // ---- write-path health -------------------------------------------------

  /**
   * The failure this exists to catch: a socket that is open, receiving CLOCK
   * frames every five seconds, and looks perfectly healthy — while every frame
   * we send is discarded. That state cost a whole live draft. Receiving proves
   * the server is broadcasting to us; it says nothing about whether our writes
   * are parsed, so write health has to be measured in the write direction.
   *
   * PING is the only frame that is both harmless and answerable, so it is the
   * canary. An unanswered PING is treated as a broken socket, not as "ESPN
   * doesn't answer PING" — which is precisely the excuse that hid the fault.
   */
  async probeWritePath() {
    // Every inbound frame is newline-terminated. Ours were not, which is the
    // leading suspect for why they were never parsed. Try each framing until
    // one is acknowledged rather than guessing.
    // \n is established (§6.0). Retry it before considering anything else — a
    // server that is briefly not processing verbs, as during a draft-room
    // rebuild, must not cause a wrong framing to be adopted for the session.
    for (const term of ['\n', '\n', '\n', '', '\r\n']) {
      const tag = `PING%20${Date.now()}`;
      const got = this.expect((f) => f.verb === 'PONG' && f.raw.includes(tag), 5000);
      this.terminator = term;
      this.send(`PING ${tag}`, { quiet: true, raw: true });
      if (await got) {
        this.writeHealthy = true;
        this.missedPongs = 0;
        this.log.sys(`write path OK with terminator ${JSON.stringify(term)}`);
        this.emit('writehealth', { healthy: true, terminator: term });
        return { ok: true, terminator: term };
      }
    }
    this.writeHealthy = false;
    this.log.sys('WRITE PATH DEAD — no framing produced a PONG; this socket can receive but not write');
    this.emit('writehealth', { healthy: false, terminator: null });
    return { ok: false };
  }

  // ---- heartbeat ---------------------------------------------------------

  _startHeartbeat() {
    this._stopHeartbeat();
    this.hb = setInterval(() => this.ping(), HEARTBEAT_MS);
    this.ping();
  }

  _stopHeartbeat() {
    if (this.hb) clearInterval(this.hb);
    this.hb = null;
  }

  ping() {
    const tag = `PING%20${Date.now()}`;
    const sentAt = Date.now();
    this.pendingPings.set(tag, sentAt);
    this.send(`PING ${tag}`, { quiet: true });

    // Judge this heartbeat rather than firing and forgetting.
    setTimeout(() => {
      if (!this.pendingPings.has(tag)) return;      // answered
      this.pendingPings.delete(tag);
      this.missedPongs = (this.missedPongs || 0) + 1;
      this.log.sys(`heartbeat unanswered (${this.missedPongs} in a row)`);
      if (this.missedPongs >= 2 && this.writeHealthy !== false) {
        this.writeHealthy = false;
        this.log.sys('WRITE PATH LOST — tearing the socket down rather than pretending it works');
        this.emit('writehealth', { healthy: false, terminator: this.terminator });
        this.dropForTest();                          // close triggers reconnect
      }
    }, HEARTBEAT_TIMEOUT_MS);
  }

  /**
   * Liveness proof.
   *
   * ESPN's socket does not answer PING. Measured on a live draft: 23 PINGs
   * sent, zero PONGs received. The `PONG` documented in espn-draft-api.md §6.2
   * belongs to the HTTP fallback only, and building the gate on it made every
   * write experiment abort.
   *
   * What the server does emit unprompted is CLOCK, roughly every five seconds
   * while a draft runs. Receiving one proves the server still associates this
   * socket with our team — which is exactly the fact an evicted socket lacks,
   * and the fact whose absence caused the previous session's false negatives.
   * It does not prove our writes are accepted; only an echo does that, and
   * that is what the experiments measure.
   */
  isLive() {
    return (
      this.connected &&
      !this.evicted &&
      this.writeHealthy === true &&
      this.lastInboundAt > 0 &&
      Date.now() - this.lastInboundAt < LIVENESS_WINDOW_MS
    );
  }

  /**
   * Liveness in the direction that matters. Only a PONG counts: it is the one
   * response that proves a frame we sent was received *and parsed*. Accepting
   * an unrelated inbound frame here is what let a write-dead socket pass as
   * live for an entire draft.
   */
  async proveLive(timeoutMs = 8000) {
    if (!this.connected) return { live: false, reason: 'not connected' };
    if (this.evicted) return { live: false, reason: 'evicted' };

    const started = Date.now();
    const tag = `PING%20${started}`;
    const got = this.expect((f) => f.verb === 'PONG' && f.raw.includes(tag), timeoutMs);
    this.pendingPings.set(tag, started);
    this.send(`PING ${tag}`, { quiet: true });
    const frame = await got;
    if (!frame) {
      return {
        live: false,
        reason: `no PONG within ${timeoutMs}ms — writes are not being parsed`,
        writeHealthy: this.writeHealthy,
        terminator: JSON.stringify(this.terminator),
        lastInboundAgoMs: this.lastInboundAt ? Date.now() - this.lastInboundAt : null,
      };
    }
    return { live: true, rttMs: Date.now() - started, terminator: this.terminator };
  }

  // ---- io ----------------------------------------------------------------

  send(msg, { quiet = false } = {}) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      this.log.sys(`send dropped (socket not open): ${msg}`);
      return false;
    }
    this.ws.send(msg + (this.terminator ?? ''));
    this.stats.framesOut += 1;
    this.log.frame('out', msg, { quiet });
    this.emit('sent', msg);
    return true;
  }

  /** True only while a PING has been answered recently. */
  canWrite() {
    return this.connected && !this.evicted && this.writeHealthy === true;
  }

  /** Same verb over the documented HTTP fallback (§6.2). Returns the body. */
  async sendHttp(verb, args = []) {
    const url = httpVerbUrl({ leagueId: this.cfg.leagueId, verb, args, token: this.token });
    this.log.frame('http-out', `${verb} ${args.join(' ')}`);
    const res = await fetch(url, {
      headers: { cookie: this.cfg.cookieHeader, origin: 'https://fantasy.espn.com' },
    });
    const body = await res.text();
    this.log.frame('http-in', `${res.status} ${JSON.stringify(body).slice(0, 120)}`);
    return { status: res.status, body };
  }

  _onMessage(wire) {
    this.stats.framesIn += 1;
    this.lastInboundAt = Date.now();
    // Frames arrive newline-terminated; the terminator is framing, not data,
    // and leaving it on breaks exact-match comparisons like the PONG tag.
    const raw = wire.replace(/\r?\n$/, '');
    const sp = raw.indexOf(' ');
    const verb = sp === -1 ? raw : raw.slice(0, sp);
    const rest = sp === -1 ? '' : raw.slice(sp + 1);
    const args = rest.length ? rest.split(' ') : [];
    const frame = { verb, args, rest, raw, at: Date.now() };

    if (verb === 'PONG') {
      const tag = args[0];
      const sentAt = this.pendingPings.get(tag);
      if (sentAt) {
        this.lastPongRttMs = Date.now() - sentAt;
        this.pendingPings.delete(tag);
      }
      this.lastPongAt = Date.now();
    }

    if (verb === 'LEFT' && String(args[0]) === String(this.cfg.teamId)) {
      this.evicted = true;
      this.evictionCount += 1;
      this.evictionStreak += 1;
      this.log.sys(`EVICTED — another client took team ${this.cfg.teamId}`);
      this.emit('evicted', frame);
    }

    this.log.frame('in', raw, { quiet: verb === 'CLOCK' || verb === 'PONG' });
    this.emit('frame', frame);
    this.emit(`frame:${verb}`, frame);
  }

  // ---- awaiting ----------------------------------------------------------

  /**
   * Resolve with the first inbound frame matching `matcher`, or null on
   * timeout. A null result is only meaningful when liveness was proved
   * independently — see the note at the top of this file.
   */
  expect(matcher, timeoutMs = 8000) {
    const test = typeof matcher === 'function'
      ? matcher
      : (f) => matcher.test(f.raw);
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        this.off('frame', onFrame);
        resolve(null);
      }, timeoutMs);
      const onFrame = (f) => {
        let ok = false;
        try { ok = test(f); } catch { ok = false; }
        if (!ok) return;
        clearTimeout(timer);
        this.off('frame', onFrame);
        resolve(f);
      };
      this.on('frame', onFrame);
    });
  }

  /** Collect every matching frame for a fixed window. */
  collect(matcher, windowMs) {
    const test = typeof matcher === 'function' ? matcher : (f) => matcher.test(f.raw);
    const hits = [];
    const onFrame = (f) => { try { if (test(f)) hits.push(f); } catch { /* ignore */ } };
    this.on('frame', onFrame);
    return new Promise((resolve) => {
      setTimeout(() => { this.off('frame', onFrame); resolve(hits); }, windowMs);
    });
  }
}

module.exports = { DraftClient, HEARTBEAT_MS };
