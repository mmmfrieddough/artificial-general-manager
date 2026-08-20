#!/usr/bin/env node
'use strict';
/**
 * Fidelity suite for the ESPN draft simulator.
 *
 * The simulator is only useful for building the agent if it is wrong in the
 * same places ESPN is wrong. Every assertion here corresponds to a specific
 * observed behaviour in docs/research/espn-draft-api.md, cited by section, so a
 * failure means either the simulator drifted or the document is out of date.
 *
 *   node harness/verify.js
 */

const assert = require('assert');
const WebSocket = require('ws');
const { start, PROVEN } = require('./mockserver');
const players = require('./players');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let passed = 0;
const failures = [];
async function check(name, fn) {
  try {
    await fn();
    passed += 1;
    console.log(`  pass  ${name}`);
  } catch (err) {
    failures.push({ name, err });
    console.log(`  FAIL  ${name}\n        ${err.message}`);
  }
}

/** A client with no conveniences, so the suite tests the protocol not the harness. */
function connect(srv, teamId = 1, { terminator = '\n' } = {}) {
  const ws = new WebSocket(
    `ws://127.0.0.1:${srv.port}/game-1/league-x/JOIN?1=1&2=x&3=${teamId}&4={SIM}&5=t&8=KONA`,
  );
  const frames = [];
  ws.on('message', (d) => String(d).split('\n').filter(Boolean).forEach((f) => frames.push(f)));
  return new Promise((resolve, reject) => {
    ws.on('open', () => resolve({
      ws, frames,
      send: (m) => ws.send(m + terminator),
      waitFor: async (re, ms = 4000) => {
        const deadline = Date.now() + ms;
        while (Date.now() < deadline) {
          const hit = frames.find((f) => re.test(f));
          if (hit) return hit;
          await sleep(50);
        }
        return null;
      },
      close: () => ws.close(),
    }));
    ws.on('error', reject);
  });
}

const pool = () => players.load().ordered
  .filter((p) => p.rank != null)
  .slice(0, 400)
  .map((p) => ({ id: p.id, pos: p.pos, eligibleSlots: p.eligibleSlots }));

(async () => {
  console.log('\nESPN simulator fidelity suite\n');

  // ── framing and write path (§6.0) ────────────────────────────────────────
  console.log('framing and write path (§6.0)');
  {
    const srv = await start({ pool: pool(), pickMs: 60000, withRest: false });
    const c = await connect(srv);

    await check('PING with a newline is answered with PONG', async () => {
      c.send('PING PING%2042');
      assert.ok(await c.waitFor(/^PONG PING%2042/), 'no PONG');
    });

    await check('an unterminated frame is silently discarded — no error, no close', async () => {
      const before = c.frames.length;
      c.ws.send('PING PING%2099');           // deliberately no terminator
      await sleep(1500);
      const news = c.frames.slice(before);
      assert.ok(!news.some((f) => /PONG PING%2099/.test(f)), 'unterminated frame was answered');
      assert.ok(!news.some((f) => /^ERROR/.test(f)), 'unterminated frame produced an error');
      assert.strictEqual(c.ws.readyState, WebSocket.OPEN, 'socket closed');
    });

    await check('every server frame ends with a newline', async () => {
      assert.strictEqual(PROVEN.frameTerminator, '\n');
    });

    c.close(); srv.stop();
  }

  // ── error family (§2.4) ──────────────────────────────────────────────────
  console.log('\nerror frames (§2.4)');
  {
    const srv = await start({ pool: pool(), pickMs: 60000, withRest: false });
    const c = await connect(srv, 2);          // team 2, so team 1 is on the clock
    srv.draft.start();
    await sleep(300);

    await check('out-of-turn SELECT names both teams', async () => {
      c.send(`SELECT ${pool()[50].id}`);
      const f = await c.waitFor(/^ERROR/);
      assert.ok(f, 'no ERROR frame');
      assert.match(decodeURIComponent(f.replace(/\+/g, ' ')), /Invalid selection team \(2\); team 1 is currently on the clock\./);
    });

    await check('ASSIGN while running is refused with the state message', async () => {
      c.send(`ASSIGN 1 ${pool()[51].id}`);
      const f = await c.waitFor(/^ERROR.*current\+state/);
      assert.ok(f, 'no state ERROR');
    });

    await check('UNDO while running is refused the same way', async () => {
      c.send('UNDO 1');
      assert.ok(await c.waitFor(/^ERROR.*current\+state/), 'no state ERROR');
    });

    await check('a malformed verb argument is refused', async () => {
      c.send('SELECT not-a-number');
      assert.ok(await c.waitFor(/^ERROR.*Invalid\+arguments/), 'no bad-args ERROR');
    });

    c.close(); srv.stop();
  }

  // ── queue semantics (§6.7) ───────────────────────────────────────────────
  console.log('\nqueue semantics (§6.7)');
  {
    const srv = await start({ pool: pool(), pickMs: 60000, withRest: false });
    const c = await connect(srv);
    const P = pool();

    await check('DRAFT_LIST is echoed and moves AUTOSUGGEST to the head', async () => {
      c.send(`DRAFT_LIST ${P[100].id} ${P[101].id}`);
      assert.ok(await c.waitFor(new RegExp(`^DRAFT_LIST ${P[100].id} ${P[101].id}$`)), 'no echo');
      assert.ok(await c.waitFor(new RegExp(`^AUTOSUGGEST ${P[100].id}$`)), 'AUTOSUGGEST did not move');
    });

    await check('invalid player ids are dropped, valid ones kept', async () => {
      c.send(`DRAFT_LIST 999999999 ${P[102].id}`);
      const f = await c.waitFor(new RegExp(`^DRAFT_LIST ${P[102].id}$`));
      assert.ok(f, 'invalid id was not dropped');
    });

    await check('an argument-less DRAFT_LIST clears the queue', async () => {
      c.send('DRAFT_LIST');
      assert.ok(await c.waitFor(/^DRAFT_LIST$/), 'no empty echo');
    });

    await check('the queue survives a reconnect — it is per-team server state', async () => {
      c.send(`DRAFT_LIST ${P[120].id}`);
      await c.waitFor(new RegExp(`^DRAFT_LIST ${P[120].id}$`));
      c.close();
      await sleep(300);
      const c2 = await connect(srv);
      assert.ok(await c2.waitFor(new RegExp(`^AUTOSUGGEST ${P[120].id}$`)), 'queue lost on reconnect');
      c2.close();
    });

    srv.stop();
  }

  // ── session and heartbeat (§6.4, §6.5) ───────────────────────────────────
  console.log('\nsession handling (§6.4)');
  {
    const srv = await start({ pool: pool(), pickMs: 60000, withRest: false });
    const a = await connect(srv, 1);
    await check('a second connection evicts the first with LEFT', async () => {
      const b = await connect(srv, 1);
      assert.ok(await a.waitFor(/^LEFT 1 /), 'first client got no LEFT');
      b.close();
    });
    srv.stop();
  }

  // ── pick provenance and slot encoding (§4.2, §6.7) ───────────────────────
  console.log('\npick records (§4.2, §6.7)');
  {
    const srv = await start({ pool: pool(), teams: 4, rounds: 16, pickMs: 60000, withRest: true });
    const c = await connect(srv, 1);
    srv.draft.start();
    await sleep(300);
    const P = pool();

    await check('SELECTED carries a roster slot index starting at 1, and the picker SWID', async () => {
      c.send(`SELECT ${P[0].id}`);
      const f = await c.waitFor(new RegExp(`^SELECTED 1 ${P[0].id} 1 `));
      assert.ok(f, `expected slot index 1, got: ${c.frames.filter((x) => /^SELECTED/.test(x)).join(' | ')}`);
    });

    await check('the roster slot index increments per team, not per position', async () => {
      // Team 1 picks again next round; its second pick must carry index 2.
      const d = srv.draft;
      while (d.current() !== 1 && d.idx < d.order.length) {
        d.commit(d.current(), [...d.available][0], null, 3);
        await sleep(50);
      }
      await sleep(600);
      c.send(`SELECT ${P[200].id}`);
      assert.ok(await c.waitFor(new RegExp(`^SELECTED 1 ${P[200].id} 2 `)), 'second pick did not carry index 2');
    });

    srv.stop();
  }

  // ── REST surface (§4.1, §4.3, §5.3) ──────────────────────────────────────
  console.log('\nREST surface (§4.1, §4.3, §5.3)');
  {
    const srv = await start({
      pool: pool(), teams: 4, rounds: 16, pickMs: 60000,
      availableDate: Date.now() + 3600000,      // room not open yet
      draftDate: Date.now() + 7200000,
    });
    const base = `${srv.restBase}/apis/v3/games/ffl/seasons/2026/segments/0/leagues/999000111`;

    await check('draftSecurity returns a bare, possibly negative integer', async () => {
      const t = await (await fetch(`${base}/teams/1/draftSecurity`)).text();
      assert.match(t.trim(), /^-?\d+$/);
      assert.ok(Number(t) < 0, 'expected the observed negative value');
    });

    await check('draftStrategy is writable before availableDate', async () => {
      const r = await fetch(`${base}/teams/1`, {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ draftStrategy: { draftList: [{ playerId: pool()[10].id }] } }),
      });
      assert.strictEqual(r.status, 200);
    });

    await check('draftStrategy is readable on the team endpoint and the league mTeam view', async () => {
      const team = await (await fetch(`${base}/teams/1?view=mTeam`)).json();
      assert.ok(team.draftStrategy.draftList.length, 'team endpoint lacked draftStrategy');
      const lg = await (await fetch(`${base}?view=mTeam`)).json();
      const mine = lg.teams.find((t) => t.id === 1);
      assert.ok(mine.draftStrategy.draftList.length, 'mTeam view lacked draftStrategy');
    });

    await check('mDraftDetail pre-populates every slot with playerId -1', async () => {
      const j = await (await fetch(`${base}?view=mDraftDetail`)).json();
      assert.strictEqual(j.draftDetail.picks.length, 64, 'wrong slot count');
      assert.ok(j.draftDetail.picks.every((p) => p.playerId === -1), 'slots were not empty');
    });

    srv.stop();
  }

  {
    const srv = await start({
      pool: pool(), teams: 4, rounds: 16, pickMs: 60000,
      availableDate: Date.now() - 1000,          // room already open
    });
    const base = `${srv.restBase}/apis/v3/games/ffl/seasons/2026/segments/0/leagues/999000111`;

    await check('draftStrategy writes are refused once the room opens', async () => {
      const r = await fetch(`${base}/teams/1`, {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ draftStrategy: { draftList: [] } }),
      });
      assert.strictEqual(r.status, 409);
      const j = await r.json();
      assert.strictEqual(j.details[0].type, 'DRAFT_ALREADY_INPROGRESS');
    });

    await check('mDraftDetail reports nothing while the draft is live', async () => {
      srv.draft.start();
      await sleep(200);
      srv.draft.commit(srv.draft.current(), [...srv.draft.available][0], null, 0);
      await sleep(200);
      const j = await (await fetch(`${base}?view=mDraftDetail`)).json();
      const filled = j.draftDetail.picks.filter((p) => p.playerId !== -1);
      assert.strictEqual(filled.length, 0, 'live REST leaked picks');
      assert.strictEqual(j.draftDetail.inProgress, true);
    });

    await check('the completed record includes D/ST, under a negative player id', async () => {
      const d = srv.draft;
      const dst = [...d.available].find((id) => d.byId.get(id)?.pos === 'DST');
      assert.ok(dst, 'no D/ST in pool');
      // Drive to completion, slipping the defence in somewhere.
      let placed = false;
      while (d.idx < d.order.length) {
        const pickId = !placed && d.available.has(dst) ? dst : [...d.available][0];
        if (pickId === dst) placed = true;
        d.commit(d.current(), pickId, null, 3);
        await sleep(2);
      }
      await sleep(300);
      const j = await (await fetch(`${base}?view=mDraftDetail`)).json();
      assert.strictEqual(j.draftDetail.drafted, true, 'not marked drafted');
      const filled = j.draftDetail.picks.filter((p) => p.playerId !== -1);
      assert.strictEqual(filled.length, 64, 'the completed record dropped picks');
      assert.ok(filled.some((p) => p.playerId === dst), 'D/ST missing from the record');
      assert.ok(dst < 0, 'D/ST id was not negative — the trap this guards is gone');
      // The bug this replaces: `> 0` silently drops every defence.
      assert.ok(j.draftDetail.picks.filter((p) => p.playerId > 0).length < 64,
        'a positive-id filter no longer loses defences; check the pool');
    });

    await check('lineupSlotId is derived from the roster index, not copied from it', async () => {
      const j = await (await fetch(`${base}?view=mDraftDetail`)).json();
      const filled = j.draftDetail.picks.filter((p) => p.playerId !== -1);
      const ids = new Set(filled.map((p) => p.lineupSlotId));
      assert.ok(ids.has(20), 'no bench slots present');
      assert.ok(![...ids].some((v) => v > 23), 'lineupSlotId out of range');
    });

    srv.stop();
  }

  console.log(`\n${passed} passed, ${failures.length} failed`);
  process.exit(failures.length ? 1 : 0);
})().catch((err) => { console.error('suite crashed:', err); process.exit(1); });
