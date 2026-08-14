#!/usr/bin/env node
'use strict';
/**
 * Draft harness entry point.
 *
 * Runs a draft end to end: holds the socket, keeps our team out of autopick,
 * optionally drives the other seats, and works through the experiment battery
 * in whatever windows the draft leaves open.
 *
 * Usage:
 *   node harness/run.js --league 123456 --team 1                  # mock
 *   node harness/run.js --league 123456 --team 1 --lm --drive-others --real
 *   node harness/run.js --league 123456 --team 1 --observe         # no writes
 *
 * Flags:
 *   --lm             commissioner verbs are available (PAUSE/UNDO/SET/ASSIGN)
 *   --drive-others   pick for other teams as their clock runs down
 *   --real           this is a real league: destructive experiments are skipped
 *   --observe        never write anything; record and report only
 *   --no-experiments run the safety controller alone
 *   --rounds N       total rounds (default 16), used for roster shaping
 *   --teams N        team count, used for round numbering
 */

const fs = require('fs');
const path = require('path');

const { bootstrap, espnFetch, READS } = require('./session');
const { DraftClient } = require('./client');
const { DraftState } = require('./state');
const { Controller } = require('./controller');
const { EXPERIMENTS } = require('./experiments');
const { decodeInit } = require('./init');
const players = require('./players');

// ---- config ---------------------------------------------------------------

const ARGV = process.argv.slice(2);
const flag = (n) => ARGV.includes(`--${n}`);
const opt = (n, d = null) => {
  const i = ARGV.indexOf(`--${n}`);
  return i !== -1 && ARGV[i + 1] && !ARGV[i + 1].startsWith('--') ? ARGV[i + 1] : d;
};

const SELFTEST = flag('selftest');

const cfg = {
  leagueId: opt('league', process.env.LG) || (SELFTEST ? '999000111' : null),
  teamId: opt('team', process.env.TM || '1'),
  season: opt('season', '2026'),
  profileDir: opt('profile', path.join(__dirname, '..', 'profile')),
  lm: flag('lm'),
  driveOthers: flag('drive-others'),
  real: flag('real'),
  mock: !flag('real'),
  observe: flag('observe'),
  experiments: !flag('no-experiments') && !flag('observe'),
  rounds: Number(opt('rounds', '16')),
  teamCount: Number(opt('teams', '0')) || null,
  ourSafetyMs: Number(opt('our-safety', '15000')),
  otherSafetyMs: Number(opt('other-safety', '25000')),
  // Hold the clock only while an experiment wants it. `--burn-clock` restores
  // the "use the whole window" behaviour a real drafting agent would want.
  promptPicks: !flag('burn-clock'),
  tickMs: 250,
};

if (!cfg.leagueId) {
  console.error('usage: node harness/run.js --league <id> --team <n> [--lm] [--drive-others] [--real]');
  process.exit(2);
}

// ---- logging --------------------------------------------------------------

const OUT = path.join(__dirname, '..', 'captures');
fs.mkdirSync(OUT, { recursive: true });
const stamp = new Date().toISOString().replace(/[:.]/g, '-');
const base = path.join(OUT, `harness-${stamp}`);
const frameLog = fs.createWriteStream(`${base}-frames.jsonl`);
const eventLog = fs.createWriteStream(`${base}-events.jsonl`);

const ts = () => new Date().toISOString().slice(11, 23);
const log = {
  frame(dir, raw, { quiet = false } = {}) {
    frameLog.write(JSON.stringify({ at: new Date().toISOString(), dir, raw }) + '\n');
    if (quiet) return;
    const shown = raw.startsWith('INIT') ? `INIT <${raw.length} chars>` : raw.slice(0, 220);
    console.log(`${ts()} ${dir === 'in' ? '<--' : dir === 'out' ? '-->' : dir} ${shown}`);
  },
  sys(msg) {
    eventLog.write(JSON.stringify({ at: new Date().toISOString(), kind: 'sys', msg }) + '\n');
    console.log(`${ts()} ··· ${msg}`);
  },
  event(obj) {
    eventLog.write(JSON.stringify({ at: new Date().toISOString(), ...obj }) + '\n');
  },
  banner(msg) {
    console.log(`\n${'─'.repeat(72)}\n${msg}\n${'─'.repeat(72)}`);
  },
};

// ---- main -----------------------------------------------------------------

const results = [];
const findings = {};
let currentExperiment = null;
let selftestSrv = null;
const completed = new Set();
const attempts = new Map();      // experiment id -> tries
const retryAfter = new Map();    // experiment id -> earliest retry time
const MAX_ATTEMPTS = 4;
const RETRY_COOLDOWN_MS = 20000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  players.load();
  log.banner(
    `ESPN draft harness\n` +
    `  league ${cfg.leagueId}  team ${cfg.teamId}  season ${cfg.season}\n` +
    `  mode: ${cfg.observe ? 'observe-only' : cfg.real ? 'REAL league' : 'mock'}` +
    `${cfg.lm ? ' +commissioner' : ''}${cfg.driveOthers ? ' +driving others' : ''}\n` +
    `  experiments: ${cfg.experiments ? EXPERIMENTS.length + ' queued' : 'disabled'}\n` +
    `  logs: ${base}-*`,
  );

  let session;
  if (SELFTEST) {
    const { start } = require('./mockserver');
    const pool = players.load().ordered
      .filter((p) => p.rank != null)
      .slice(0, 600)
      .map((p) => ({ id: p.id, pos: p.pos, eligibleSlots: p.eligibleSlots }));

    // Mirror the real pre-draft setup so the P-series is exercised: a short
    // list of low-ranked WRs, round rules naming other positions, and the top
    // three excluded.
    const lowWR = pool.filter((p) => p.pos === 'WR').slice(-3).map((p) => p.id);
    const roundStrategy = [
      { roundId: 0, positionIds: [1], statId: -1 },
      { roundId: 1, positionIds: [4], statId: -1 },
    ];
    for (let r = 2; r < cfg.rounds; r += 1) roundStrategy.push({ roundId: r, positionIds: [-1], statId: -1 });
    const preDraft = {
      [Number(cfg.teamId)]: {
        draftList: lowWR,
        excludedPlayerIds: pool.slice(0, 3).map((p) => p.id),
        positionStrategy: [{ positionId: 1, minimum: 0, maximum: 1 }],
        roundStrategy,
      },
    };

    // --hyp k=v,k=v lets verify.js drive the server across both answers to a
    // question, which is how an experiment is checked for discriminating power.
    const hypotheses = {};
    for (const kv of String(opt('hyp', '')).split(',').filter(Boolean)) {
      const [k, v] = kv.split('=');
      hypotheses[k] = v === 'true' ? true : v === 'false' ? false : Number.isFinite(Number(v)) ? Number(v) : v;
    }

    const srv = await start({
      teams: cfg.teamCount || 4,
      rounds: cfg.rounds,
      pickMs: Number(opt('pick-ms', '20000')),
      pool,
      preDraft,
      hypotheses,
      faults: {
        goWriteDeadAfterMs: opt('write-dead-after') ? Number(opt('write-dead-after')) : null,
        requireTerminator: !flag('no-terminator-check'),
      },
    });
    findings.preDraft = preDraft[Number(cfg.teamId)];
    selftestSrv = srv;
    log.sys(`self-test server on ws://127.0.0.1:${srv.port} — no ESPN traffic`);
    cfg.wsOverride = `ws://127.0.0.1:${srv.port}`;
    cfg.teamCount = cfg.teamCount || 4;
    session = {
      swid: '{SELFTEST}', cookieHeader: '', security: 0, token: 'selftest',
      leagueId: cfg.leagueId, teamId: cfg.teamId, season: cfg.season,
    };
  } else {
    session = await bootstrap(cfg);
    log.sys(`draftSecurity ${session.security}`);
  }

  const state = new DraftState(cfg);
  const client = new DraftClient({ ...cfg, ...session }, log);
  const ctl = new Controller({ client, state, cfg, log });

  client.on('frame', (f) => {
    try { state.apply(f); } catch (err) { log.sys(`state error on ${f.verb}: ${err.message}`); }
  });

  // A reconnect mid-draft has no other way to learn which players are gone:
  // REST reports nothing until the draft ends (§4.1).
  client.on('frame:INIT', (f) => {
    const decoded = decodeInit(f.args[0], Number(cfg.leagueId));
    if (!decoded) return log.sys('INIT did not decode at the documented stride');
    const known = state.drafted.size;
    // The decode is known to be imperfect — it reports fewer slots than the
    // draft has. Marking a player drafted who is not would make us skip him
    // for the rest of the draft, so only ids that exist in the player index
    // are trusted, and a misaligned field becomes a no-op instead of damage.
    let rejected = 0;
    for (const p of decoded.filled) {
      if (players.get(p.playerId)) state.drafted.add(p.playerId);
      else rejected += 1;
    }
    log.sys(
      `INIT: ${decoded.recordCount} pick slots, ${decoded.filled.length} filled, ` +
      `${rejected} rejected as implausible (board knew ${known}, now ${state.drafted.size})`,
    );
    log.event({ kind: 'init-decode', recordCount: decoded.recordCount, filled: decoded.filled });
  });
  client.on('evicted', () => log.sys('another client took our seat — will reconnect with backoff'));
  client.on('open', async ({ generation }) => {
    if (generation > 1) log.sys('reconnected; INIT should replay state');
  });

  // The draft room does not exist until availableDate, and joining early is
  // refused. Wait it out rather than dying at startup.
  for (let attempt = 1; ; attempt += 1) {
    try {
      await client.connect();
      break;
    } catch (err) {
      const waitMs = Math.min(15000, 3000 * attempt);
      log.sys(`initial join failed (${err.message}); retrying in ${waitMs}ms — the room may not be open yet`);
      await sleep(waitMs);
    }
  }
  await sleep(2500);

  // Establish a known starting point: manual control, empty queue.
  if (!cfg.observe) {
    await ctl.setAutodraft(false).catch((e) => log.sys(`initial AUTODRAFT false failed: ${e.message}`));
  }

  if (!cfg.teamCount && !SELFTEST) {
    // Infer team count from the pre-populated pick schedule rather than asking.
    const rest = await restGet(session, '?view=mDraftDetail').catch(() => null);
    const picks = rest?.json?.draftDetail?.picks || [];
    if (picks.length) {
      const teams = new Set(picks.map((p) => p.teamId));
      cfg.teamCount = teams.size;
      cfg.rounds = Math.round(picks.length / teams.size) || cfg.rounds;
      log.sys(`inferred ${cfg.teamCount} teams x ${cfg.rounds} rounds from the pick schedule`);
    }
  }

  // The pre-draft strategy is read-only once the room opens (§5.3), but it is
  // still readable — and the P-series experiments are meaningless without it.
  // Note it lives on the *league* mTeam view; the team endpoint omits it.
  if (!SELFTEST) {
    const t = await restGet(session, '?view=mTeam').catch(() => null);
    const mine = t?.json?.teams?.find((x) => Number(x.id) === Number(cfg.teamId));
    const ds = mine?.draftStrategy;
    if (ds) {
      findings.preDraft = {
        draftList: (ds.draftList || []).map((x) => x.playerId),
        excludedPlayerIds: ds.excludedPlayerIds || [],
        positionStrategy: ds.positionStrategy || [],
        roundStrategy: (ds.roundStrategy || []).filter(
          (r) => JSON.stringify(r.positionIds) !== '[-1]',
        ),
      };
      log.sys(
        `pre-draft strategy: list=[${findings.preDraft.draftList.map(players.name).join(', ')}] ` +
        `excluded=${findings.preDraft.excludedPlayerIds.length} ` +
        `rules=${JSON.stringify(findings.preDraft.roundStrategy)}`,
      );
    } else {
      log.sys('no pre-draft draftStrategy found — the P-series experiments will not run');
    }
  }

  const ctx = makeCtx({ client, state, ctl, session });

  if (selftestSrv) {
    log.sys('starting the self-test draft');
    selftestSrv.draft.start();
  }

  // The controller yields the clock only while the scheduler has a use for it.
  ctl.workPending = () =>
    Boolean(currentExperiment) ||
    (cfg.experiments && EXPERIMENTS.some((e) => eligible(e, state, client, ctl)));

  // ---- the two loops ------------------------------------------------------

  // One tick at a time. Ticks await socket round trips, so an unguarded
  // interval stacks them and turns a single stuck write into a flood.
  let ticking = false;
  const controllerLoop = setInterval(async () => {
    if (cfg.observe || ticking) return;
    ticking = true;
    try { await ctl.tick(); } catch (err) { log.sys(`controller tick error: ${err.message}`); }
    finally { ticking = false; }
  }, cfg.tickMs);

  let statusLine = '';
  const statusLoop = setInterval(() => {
    const s = state.summary();
    if (s !== statusLine) { statusLine = s; log.event({ kind: 'status', summary: s }); }
  }, 2000);

  const experimentLoop = setInterval(() => {
    if (!cfg.experiments || currentExperiment) return;
    const next = pickExperiment(state, client, ctl);
    if (next) runExperiment(next, ctx).catch((err) => log.sys(`experiment crash: ${err.message}`));
  }, 1000);

  // ---- completion ---------------------------------------------------------

  const done = new Promise((resolve) => {
    client.on('frame:STATE', (f) => { if (Number(f.args[0]) === 2) resolve('draft complete'); });
    process.on('SIGINT', () => resolve('interrupted'));
  });

  const reason = await done;
  log.banner(`Draft loop ending: ${reason}`);
  clearInterval(controllerLoop);
  clearInterval(statusLoop);
  clearInterval(experimentLoop);

  if (currentExperiment) {
    log.sys(`waiting for in-flight experiment ${currentExperiment}`);
    await Promise.race([sleep(20000), waitUntil(() => !currentExperiment, 20000)]);
  }

  const reconciliation = await reconcile(session, state).catch((err) => ({ error: String(err.message || err) }));
  await writeReport({ state, ctl, client, reconciliation, reason });

  client.close();
  frameLog.end();
  eventLog.end();
  await sleep(300);
  process.exit(0);
}

// ---- experiment scheduling ------------------------------------------------

// --only <csv> restricts the battery, so one question can be isolated.
const ONLY = String(opt('only', '')).split(',').filter(Boolean);

function eligible(exp, state, client, ctl) {
  if (ONLY.length && !ONLY.includes(exp.id)) return false;
  if (completed.has(exp.id)) return false;
  if ((retryAfter.get(exp.id) ?? 0) > Date.now()) return false;
  // Nothing that writes may run on a socket whose write path is unproven.
  if (!client.canWrite()) return false;
  const r = exp.requires || {};
  if (r.mockOnly && cfg.real) return false;
  if (r.lm && !cfg.lm) return false;
  if (r.driveOthers && !cfg.driveOthers) return false;
  if (r.after && !r.after.every((id) => completed.has(id))) return false;
  if (r.minPicks != null && state.picks.length < r.minPicks) return false;
  if (r.maxPicks != null && state.picks.length > r.maxPicks) return false;
  if (r.minRound != null && (state.round || 0) < r.minRound) return false;

  if (!client.connected || client.evicted) return false;
  if (state.complete) return false;
  if (r.any) return true;

  if (state.paused) return false;
  const remaining = state.remainingMs();
  if (remaining == null) return false;
  const floor = r.minRemainingMs ?? 12000;

  if (r.onTurn) return state.isMyTurn && remaining >= floor;
  if (r.offTurn) return !state.isMyTurn && remaining >= floor;
  return true;
}

function pickExperiment(state, client, ctl) {
  return EXPERIMENTS.find((e) => eligible(e, state, client, ctl)) || null;
}

async function runExperiment(exp, ctx) {
  currentExperiment = exp.id;
  const startedAt = Date.now();
  log.banner(`▶ ${exp.id} — ${exp.title}`);
  ctx.log.sys(`question: ${exp.question}`);

  let result;
  try {
    result = await Promise.race([
      exp.run(ctx),
      sleep(exp.timeoutMs ?? 150000).then(() => ({
        verdict: 'inconclusive', summary: 'experiment exceeded its own time budget', evidence: {},
      })),
    ]);
  } catch (err) {
    result = { verdict: 'error', summary: String(err.message || err), evidence: { stack: err.stack } };
  }

  // A negative result is a claim that ESPN does not do something. It is only
  // worth anything if our writes were being parsed on *both* sides of the
  // write — a socket that went deaf mid-experiment produces exactly the same
  // silence. This session recorded four such false negatives before the cause
  // was found, so the check is mandatory rather than advisory.
  if (result.verdict === 'answered' && result.tone === 'negative') {
    const after = await ctx.live();
    if (!after.live) {
      result = {
        verdict: 'inconclusive',
        summary: `negative result discarded — write path was not healthy after the write (${after.reason})`,
        evidence: { ...result.evidence, discardedClaim: result.summary, livenessAfter: after },
      };
    } else {
      result.evidence = { ...result.evidence, livenessAfterWrite: after };
    }
  }

  const record = {
    id: exp.id, oq: exp.oq, title: exp.title, question: exp.question,
    risk: exp.risk, gates: exp.gates,
    at: new Date(startedAt).toISOString(),
    durationMs: Date.now() - startedAt,
    round: ctx.state.round, picksAtStart: ctx.state.picks.length,
    ...result,
  };
  // Only a real answer retires a question. An experiment that could not run —
  // socket unhealthy, board too shallow, the window closing — must come back
  // around, or one transient fault silently costs us the question for the
  // whole draft.
  const tries = (attempts.get(exp.id) || 0) + 1;
  attempts.set(exp.id, tries);
  record.attempt = tries;

  if (record.verdict === 'answered' || tries >= MAX_ATTEMPTS) {
    completed.add(exp.id);
    results.push(record);
  } else {
    retryAfter.set(exp.id, Date.now() + RETRY_COOLDOWN_MS);
    log.sys(`${exp.id} inconclusive (attempt ${tries}/${MAX_ATTEMPTS}) — will retry`);
  }

  log.event({ kind: 'experiment', ...record });
  console.log(`  ${record.verdict === 'answered' ? '✓' : record.verdict === 'error' ? '✗' : '·'} ${record.verdict}: ${record.summary}`);
  currentExperiment = null;
  return record;
}

// ---- experiment context ---------------------------------------------------

function makeCtx({ client, state, ctl, session }) {
  return {
    client, state, ctl, cfg, log, findings, players,
    live: (ms) => client.proveLive(ms),
    answered: (summary, evidence = {}, tone = 'positive') => ({ verdict: 'answered', tone, summary, evidence }),
    inconclusive: (reason, evidence = {}) => ({ verdict: 'inconclusive', summary: reason, evidence }),
    waitFor: waitUntil,
    rest: (suffix) => restGet(session, suffix),
    openSecondClient: async () => {
      const second = new DraftClient(
        { ...cfg, ...session, reconnectOnEvict: false },
        { frame: () => {}, sys: (m) => log.sys(`[second] ${m}`) },
      );
      try {
        await second.connect();
        return second;
      } catch (err) {
        log.sys(`second client failed to connect: ${err.message}`);
        return null;
      }
    },
  };
}

function waitUntil(pred, timeoutMs) {
  return new Promise((resolve) => {
    const deadline = Date.now() + timeoutMs;
    const iv = setInterval(() => {
      let ok = false;
      try { ok = pred(); } catch { ok = false; }
      if (ok) { clearInterval(iv); resolve(true); }
      else if (Date.now() > deadline) { clearInterval(iv); resolve(false); }
    }, 250);
  });
}

async function restGet(session, suffix) {
  if (SELFTEST) return { status: 0, json: null, text: 'selftest: REST not exercised' };
  const url = `${READS}/seasons/${session.season}/segments/0/leagues/${session.leagueId}${suffix}`;
  const res = await espnFetch(url, session.cookieHeader);
  const text = await res.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* non-JSON */ }
  return { status: res.status, json, text };
}

// ---- post-draft reconciliation --------------------------------------------

async function reconcile(session, state) {
  if (SELFTEST) return { skipped: 'self-test: no REST record to reconcile against' };
  log.banner('Post-draft REST reconciliation');
  await sleep(4000);
  const detail = await restGet(session, '?view=mDraftDetail');
  // -1 is the unfilled-slot sentinel. Do not use `> 0`: D/ST ids are negative
  // (§4.3), and filtering them out is what produced the phantom "REST omits
  // defences" finding across four runs.
  const restPicks = (detail.json?.draftDetail?.picks || []).filter((p) => p.playerId !== -1);

  const socketPicks = state.picks;
  const byOverall = new Map(restPicks.map((p) => [p.overallPickNumber, p]));

  const slotComparison = [];
  let slotAgree = 0;
  for (const sp of socketPicks) {
    const rp = byOverall.get(sp.overall);
    if (!rp) continue;
    const agree = rp.lineupSlotId === sp.slot;
    if (agree) slotAgree += 1;
    slotComparison.push({
      overall: sp.overall,
      player: players.name(sp.playerId),
      socketSlot: sp.slot,
      restLineupSlotId: rp.lineupSlotId,
      agree,
      autoDraftTypeId: rp.autoDraftTypeId,
    });
  }

  const autoCounts = {};
  for (const p of restPicks) autoCounts[p.autoDraftTypeId] = (autoCounts[p.autoDraftTypeId] || 0) + 1;

  const missingFromRest = socketPicks
    .filter((sp) => !byOverall.has(sp.overall))
    .map((sp) => ({ overall: sp.overall, player: players.name(sp.playerId) }));

  const out = {
    restStatus: detail.status,
    restFilled: restPicks.length,
    restSlots: (detail.json?.draftDetail?.picks || []).length,
    socketPicks: socketPicks.length,
    drafted: detail.json?.draftDetail?.drafted ?? null,
    inProgress: detail.json?.draftDetail?.inProgress ?? null,
    autoDraftTypeCounts: autoCounts,
    slotAgreement: `${slotAgree}/${slotComparison.length}`,
    slotDisagreements: slotComparison.filter((s) => !s.agree),
    missingFromRest,
  };
  log.event({ kind: 'reconciliation', ...out });
  console.log(JSON.stringify(out, null, 2).slice(0, 3000));
  return out;
}

// ---- report ---------------------------------------------------------------

function timingStats(state) {
  const gaps = state.turnLog.map((t) => t.gapFromLastSelectedMs).filter((n) => n != null);
  const pct = (arr, p) => (arr.length ? [...arr].sort((a, b) => a - b)[Math.floor((arr.length - 1) * p)] : null);
  return {
    turns: state.turnLog.length,
    turnBoundaryGapMs: { min: gaps.length ? Math.min(...gaps) : null, p50: pct(gaps, 0.5), max: gaps.length ? Math.max(...gaps) : null },
    clockTotalsSeen: [...new Set(state.turnLog.map((t) => t.totalMs))],
    clockArg0Values: [...state.clockArg0].slice(0, 12),
    autosuggestChanges: state.autosuggestHistory.length,
    teamsSeen: [...state.teamsSeen],
  };
}

async function writeReport({ state, ctl, client, reconciliation, reason }) {
  const timing = timingStats(state);
  const json = {
    league: cfg.leagueId, team: cfg.teamId, season: cfg.season,
    mode: { real: cfg.real, lm: cfg.lm, driveOthers: cfg.driveOthers, observe: cfg.observe },
    endedBecause: reason,
    socketStats: client.stats,
    writeHealth: {
      terminator: JSON.stringify(client.terminator),
      healthyAtEnd: client.writeHealthy,
      missedPongsAtEnd: client.missedPongs,
    },
    experimentAttempts: Object.fromEntries(attempts),
    evictions: client.evictionCount,
    assignNeedsPause: ctl.assignNeedsPause,
    picks: state.picks,
    rosters: Object.fromEntries(state.rosters),
    autodraftFlags: Object.fromEntries(state.autodraft),
    timing,
    controllerEvents: ctl.events,
    experiments: results,
    reconciliation,
  };
  fs.writeFileSync(`${base}-results.json`, JSON.stringify(json, null, 2));

  const skipped = EXPERIMENTS.filter((e) => !completed.has(e.id));
  const lines = [];
  lines.push(`# Draft harness run — league ${cfg.leagueId}, team ${cfg.teamId}`);
  lines.push('');
  lines.push(`**Mode:** ${cfg.real ? 'real league' : 'mock'}${cfg.lm ? ', commissioner' : ''}${cfg.driveOthers ? ', driving other teams' : ''}`);
  lines.push(`**Ended:** ${reason}`);
  lines.push(`**Picks observed:** ${state.picks.length}  |  **frames in/out:** ${client.stats.framesIn}/${client.stats.framesOut}  |  **reconnects:** ${Math.max(0, client.stats.connects - 1)}  |  **evictions:** ${client.evictionCount}`);
  lines.push('');
  lines.push('## Experiment results');
  lines.push('');
  lines.push('| id | question | verdict | summary |');
  lines.push('|---|---|---|---|');
  for (const r of results) {
    lines.push(`| \`${r.id}\` | ${r.oq} | **${r.verdict}** | ${String(r.summary).replace(/\|/g, '\\|').slice(0, 220)} |`);
  }
  lines.push('');
  for (const r of results) {
    lines.push(`### ${r.id} — ${r.title}`);
    lines.push('');
    lines.push(`- **Tracked as:** ${r.oq}`);
    lines.push(`- **Question:** ${r.question}`);
    lines.push(`- **Gates:** ${r.gates || '—'}`);
    lines.push(`- **Verdict:** ${r.verdict}${r.tone ? ` (${r.tone})` : ''} — ${r.summary}`);
    lines.push('');
    lines.push('```json');
    lines.push(JSON.stringify(r.evidence ?? {}, null, 2).slice(0, 4000));
    lines.push('```');
    lines.push('');
  }
  if (skipped.length) {
    lines.push('## Not run');
    lines.push('');
    for (const e of skipped) {
      lines.push(`- \`${e.id}\` — ${e.title} (needs: ${JSON.stringify(e.requires)})`);
    }
    lines.push('');
  }
  lines.push('## Timing');
  lines.push('');
  lines.push('```json');
  lines.push(JSON.stringify(timing, null, 2));
  lines.push('```');
  lines.push('');
  lines.push('## Post-draft reconciliation');
  lines.push('');
  lines.push('```json');
  lines.push(JSON.stringify(reconciliation, null, 2).slice(0, 6000));
  lines.push('```');

  fs.writeFileSync(`${base}-report.md`, lines.join('\n'));
  log.banner(`Report: ${base}-report.md\nResults: ${base}-results.json`);
}

main().catch((err) => {
  console.error('fatal:', err);
  process.exit(1);
});
