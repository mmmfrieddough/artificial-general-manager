#!/usr/bin/env node
'use strict';
/**
 * Standalone ESPN draft simulator.
 *
 * Runs the socket and REST surfaces together so agent code can be pointed at a
 * local endpoint instead of a scheduled league. Prints the two base URLs and
 * the credentials an agent needs, then runs a draft.
 *
 *   node harness/sim.js                          # room open now, draft in 60s
 *   node harness/sim.js --open-in 0 --start-in 5 # start almost immediately
 *   node harness/sim.js --pick-ms 15000          # faster clock for iteration
 *   node harness/sim.js --scenario write-dead    # inject a known failure
 *   node harness/sim.js --no-bots                # nobody picks but us
 *
 * Scenarios reproduce failures that have actually happened, because those are
 * the ones agent code tends not to handle:
 *
 *   write-dead   the socket stays open and keeps broadcasting while silently
 *                discarding everything we send
 *   late-open    the room refuses connections until availableDate
 *   no-terminator  the server accepts unterminated frames, so a client with
 *                the bug appears to work — useful for proving a test would
 *                have caught it
 */

const { start, PROVEN, HYPOTHESES } = require('./mockserver');
const players = require('./players');

const ARGV = process.argv.slice(2);
const flag = (n) => ARGV.includes(`--${n}`);
const opt = (n, d = null) => {
  const i = ARGV.indexOf(`--${n}`);
  return i !== -1 && ARGV[i + 1] && !ARGV[i + 1].startsWith('--') ? ARGV[i + 1] : d;
};

const SCENARIO = opt('scenario', 'clean');
const TEAMS = Number(opt('teams', '4'));
const ROUNDS = Number(opt('rounds', '16'));
const PICK_MS = Number(opt('pick-ms', '90000'));
const OUR_TEAM = Number(opt('team', '1'));
const OPEN_IN = Number(opt('open-in', '0')) * 1000;      // seconds until the room opens
const START_IN = Number(opt('start-in', '60')) * 1000;   // seconds until the draft starts
const LEAGUE = opt('league', '999000111');

(async () => {
  const pool = players.load().ordered
    .filter((p) => p.rank != null)
    .slice(0, Number(opt('pool', '600')))
    .map((p) => ({ id: p.id, pos: p.pos, name: p.name, eligibleSlots: p.eligibleSlots }));

  const faults = {};
  if (SCENARIO === 'write-dead') faults.goWriteDeadAfterMs = Number(opt('write-dead-after', '30000'));
  if (SCENARIO === 'no-terminator') faults.requireTerminator = false;

  const hypotheses = {};
  for (const kv of String(opt('hyp', '')).split(',').filter(Boolean)) {
    const [k, v] = kv.split('=');
    hypotheses[k] = v === 'true' ? true : v === 'false' ? false : Number.isFinite(Number(v)) ? Number(v) : v;
  }

  const now = Date.now();
  const availableDate = now + (SCENARIO === 'late-open' ? Math.max(OPEN_IN, 20000) : OPEN_IN);
  const draftDate = now + START_IN;

  const srv = await start({
    port: Number(opt('port', '0')),
    restPort: Number(opt('rest-port', '0')),
    teams: TEAMS, rounds: ROUNDS, pickMs: PICK_MS, pool,
    leagueId: LEAGUE, availableDate, draftDate,
    hypotheses, faults,
    bots: { enabled: !flag('no-bots'), minDelayMs: Number(opt('bot-min', '1500')), maxDelayMs: Number(opt('bot-max', '6000')) },
  });

  const line = (k, v) => console.log(`  ${k.padEnd(16)} ${v}`);
  console.log('\nESPN draft simulator');
  line('scenario', SCENARIO);
  line('league', LEAGUE);
  line('teams x rounds', `${TEAMS} x ${ROUNDS}`);
  line('pick clock', `${PICK_MS / 1000}s`);
  line('opponents', flag('no-bots') ? 'none — every other seat will let its clock expire' : 'bots picking at human speed');
  console.log('\nendpoints');
  line('REST', srv.restBase);
  line('socket', `ws://127.0.0.1:${srv.port}/game-1/league-${LEAGUE}/JOIN`);
  console.log('\ncredentials (any values work; the simulator does not authenticate)');
  line('SWID', '{SIM-0000-0000}');
  line('teamId', OUR_TEAM);
  line('draftSecurity', srv.draft.draftSecurity);
  console.log('\ntiming');
  line('room opens', `${Math.round((availableDate - now) / 1000)}s — draftStrategy is writable until then`);
  line('draft starts', `${Math.round((draftDate - now) / 1000)}s`);
  console.log('\nunproven behaviour in force (switch with --hyp k=v):');
  for (const [k, v] of Object.entries({ ...HYPOTHESES, ...hypotheses })) line(`  ${k}`, v);
  console.log('');

  // Announce room opening and draft start on the same schedule ESPN would.
  const openIn = availableDate - Date.now();
  if (openIn > 0) setTimeout(() => console.log('· draft room is open — draftStrategy is now read-only'), openIn);
  setTimeout(() => {
    console.log('· draft starting');
    srv.draft.start();
  }, Math.max(0, draftDate - Date.now()));

  // A running commentary, so the simulator is legible while agent code runs.
  const seen = new Set();
  setInterval(() => {
    for (const p of srv.draft.picks) {
      if (seen.has(p.overall)) continue;
      seen.add(p.overall);
      const who = pool.find((x) => x.id === p.playerId);
      const how = { 0: 'manual', 2: 'queue', 3: 'rankings', 6: 'assigned' }[p.auto] ?? p.auto;
      console.log(
        `  pick ${String(p.overall).padStart(2)}  team ${p.team}  slot ${String(p.slot).padStart(2)}  ` +
        `${(who?.name ?? p.playerId).padEnd(24)} (${how})`,
      );
    }
    if (srv.draft.complete && !seen.has('done')) {
      seen.add('done');
      console.log(`\n· draft complete — ${srv.draft.picks.length} picks. REST now reports the full record (minus D/ST).`);
    }
  }, 500);

  process.on('SIGINT', () => { srv.stop(); process.exit(0); });
})().catch((err) => { console.error('simulator failed:', err); process.exit(1); });
