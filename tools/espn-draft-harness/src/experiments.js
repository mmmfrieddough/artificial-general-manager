'use strict';
/**
 * The experiment battery.
 *
 * Each entry is one question with one falsifiable answer. They are written to
 * be run unattended and in any order the scheduler finds room for, so each one
 * restores whatever it disturbed.
 *
 * Two rules apply to every experiment that writes:
 *
 *   - Prove liveness first. `ctx.live()` round-trips a PING. A missing echo
 *     only means something if we know the socket was connected when we wrote;
 *     the previous session nearly recorded two false negatives without this.
 *   - Never assume silence is rejection. No error frame has ever been observed
 *     from this protocol, so "no response" is reported as no response, and the
 *     side effect is checked separately.
 *
 * `risk` is about the draft, not the code:
 *   safe        — observable only on the wire
 *   costs-pick  — may consume or waste one of our picks
 *   disruptive  — changes draft-wide state (settings, pause, undo)
 */

const players = require('./players');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Undrafted players deep enough down the board that AUTOSUGGEST cannot coincide. */
function deepPicks(state, count, { from = 120, to = 400 } = {}) {
  const out = [];
  for (const p of players.load().ordered) {
    if (out.length >= count) break;
    if (state.drafted.has(p.id)) continue;
    if (p.rank == null) continue;
    if (p.rank < from || p.rank > to) continue;
    out.push(p);
  }
  return out;
}

/**
 * Deliberately miss a pick and report what autopick did with it.
 *
 * This is the only way to observe autopick's own choice, and it costs a real
 * pick plus a latched autodraft flag every time — so the helper always restores
 * manual control, whatever the outcome.
 */
async function observeExpiry(ctx, label) {
  ctx.ctl.allowExpiry();
  const remaining = ctx.state.remainingMs() ?? 90000;
  const before = new Set(ctx.state.drafted);
  const frames = await ctx.client.collect(
    (f) => ['SELECTED', 'AUTODRAFT', 'AUTOSUGGEST', 'ERROR'].includes(f.verb),
    Math.min(remaining + 15000, 130000),
  );
  const ours = frames.find((f) => f.verb === 'SELECTED' && Number(f.args[0]) === ctx.state.myTeam);
  const pickedId = ours ? Number(ours.args[1]) : null;

  // Always hand control back, echo or not.
  ctx.client.send('AUTODRAFT false');
  ctx.ctl.intendedAutodraft = false;
  await sleep(600);

  return {
    label,
    autopickTook: pickedId,
    autopickTookName: pickedId ? players.name(pickedId) : null,
    position: pickedId ? players.get(pickedId)?.pos ?? null : null,
    autodraftFrame: frames.find((f) => f.verb === 'AUTODRAFT')?.raw ?? null,
    errorFrames: frames.filter((f) => f.verb === 'ERROR').map((f) => f.raw),
    newlyDrafted: [...ctx.state.drafted].filter((id) => !before.has(id)).map((id) => players.name(id)),
  };
}

const EXPERIMENTS = [

  {
    id: 'F1-fallback-past-both-lists',
    oq: 'OQ-DRAFT-04',
    title: 'Is there anything past the end of both lists?',
    question:
      'Every autopick ever observed came from one of the two lists, so a ' +
      '"falls back to ESPN\'s rankings" layer is asserted but unevidenced. ' +
      'Exhaust the stored list entirely and keep missing: does a pick still ' +
      'happen, and what is it?',
    risk: 'costs-pick',
    requires: { onTurn: true, maxPicks: 12 },
    gates:
      'Whether a short rolling queue is safe at all. If nothing happens past the ' +
      'end of the list, the agent must guarantee list depth instead.',
    timeoutMs: 600000,
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const pre = ctx.findings.preDraft;
      const listLen = (pre?.draftList || []).length;
      if (!listLen) return ctx.inconclusive('no pre-draft list staged');

      // Nothing live may compete; the stored list must be the only source.
      ctx.client.send('DRAFT_LIST');
      await sleep(1000);

      // Drive autopick explicitly rather than relying on the latch after a
      // missed clock. Two reasons: the safety controller's watchdog correctly
      // fights an unexpected latch, and autopick fires immediately on our turn
      // instead of burning 90 seconds per round.
      const rounds = [];
      const need = listLen + 2;               // consume the list, then two past it
      ctx.ctl.intendedAutodraft = true;       // stand the watchdog down
      ctx.client.send('AUTODRAFT true');
      await ctx.client.expect((f) => f.verb === 'AUTODRAFT', 5000);

      for (let i = 0; i < need; i += 1) {
        const suggestBefore = ctx.state.autosuggest;
        // Our turn comes round once per (teams-1) opposing picks, each of which
        // can burn a full clock. A short wait here reads "we are not on the
        // clock yet" as "autopick produced nothing", which is a false negative.
        const waitMs = Math.max(300000, (ctx.cfg.teamCount || 4) * 120000);
        // Re-assert intent each round: other experiments toggle AUTODRAFT and
        // the safety watchdog will otherwise switch it back off underneath us.
        ctx.ctl.intendedAutodraft = true;
        if (ctx.state.autodraft.get(ctx.state.myTeam) !== true) {
          ctx.client.send('AUTODRAFT true');
          await sleep(400);
        }
        const frame = await ctx.client.expect(
          (f) => f.verb === 'SELECTED' && Number(f.args[0]) === ctx.state.myTeam,
          waitMs,
        );
        if (!frame) {
          rounds.push({ index: i + 1, picked: null, note: `no pick within ${waitMs}ms` });
          break;
        }
        const id = Number(frame.args[1]);
        const p = players.get(id);
        rounds.push({
          index: i + 1,
          picked: players.name(id),
          position: p?.pos ?? null,
          rank: p?.rank ?? null,
          fromStoredList: (pre.draftList || []).includes(id),
          isExcluded: (pre.excludedPlayerIds || []).includes(id),
          autosuggestBefore: suggestBefore ? players.name(suggestBefore) : null,
        });
      }

      // Hand control back whatever happened.
      ctx.client.send('AUTODRAFT false');
      ctx.ctl.intendedAutodraft = false;
      await sleep(800);

      const pastList = rounds.filter((r) => r.picked && !r.fromStoredList);
      const stopped = rounds.some((r) => r.picked === null);

      return ctx.answered(
        stopped
          ? 'Autopick STOPPED once the stored list was exhausted — there is no ' +
            'fallback layer, and the list is a hard limit.'
          : pastList.length
            ? `A fallback layer exists: ${pastList.length} pick(s) came from ` +
              `outside the stored list, starting with ${pastList[0].picked}.`
            : 'Inconclusive from the sequence — the list was never exhausted.',
        {
          storedList: (pre.draftList || []).map((id) => players.name(id)),
          excluded: (pre.excludedPlayerIds || []).map((id) => players.name(id)),
          sequence: rounds,
          picksPastEndOfList: pastList,
          anyExcludedTaken: rounds.some((r) => r.isExcluded),
          fallbackExists: !stopped && pastList.length > 0,
        },
        'warning',
      );
    },
  },

  // ────────────────── P. pre-draft strategy interaction ──────────────────
  // These depend on the draftStrategy written before availableDate, and each
  // spends one of our picks. They are the only questions that cannot be
  // answered inside a draft that is already open.

  {
    id: 'P1-roundstrategy-vs-list',
    oq: 'OQ-DRAFT-03',
    title: 'Does roundStrategy override the pre-draft draftList — and is roundId 0-indexed?',
    question:
      'roundId 0 is set to QB, roundId 1 to TE, and the draftList head is a WR. ' +
      'One expired clock in round 1 separates three hypotheses at once: QB means ' +
      'roundId is 0-indexed and binding, TE means 1-indexed and binding, WR means ' +
      'roundStrategy does not constrain autopick at all.',
    risk: 'costs-pick',
    requires: { onTurn: true, maxPicks: 8 },
    gates:
      'Whether a stale roundStrategy can silently override the agent\'s ordering. ' +
      'If it can, neutralising it becomes a mandatory setup step.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const pre = ctx.findings.preDraft;
      if (!pre?.draftList?.length) return ctx.inconclusive('no pre-draft draftList to test against');

      // Make sure nothing live is competing with the pre-draft list.
      ctx.client.send('DRAFT_LIST');
      await sleep(800);

      const res = await observeExpiry(ctx, 'P1');
      const headId = pre.draftList[0];
      const tookHead = res.autopickTook === headId;
      const tookExcluded = pre.excludedPlayerIds.includes(res.autopickTook);

      // roundId 0 -> QB, roundId 1 -> TE. Which position appears in round 1
      // identifies the indexing convention and whether the rule binds at all.
      let indexing = 'undetermined';
      let binds = null;
      if (res.position === 'QB') { indexing = '0-indexed'; binds = true; }
      else if (res.position === 'TE') { indexing = '1-indexed'; binds = true; }
      else if (tookHead) { indexing = 'not determined — rule did not bind'; binds = false; }

      return ctx.answered(
        res.autopickTook == null
          ? 'Expiry produced no pick at all.'
          : binds
            ? `roundStrategy BINDS and roundId is ${indexing} — autopick took a ` +
              `${res.position}, overriding a WR at the head of draftList.`
            : tookHead
              ? 'roundStrategy does NOT constrain autopick — it took the draftList head ' +
                'despite both round rules naming other positions.'
              : `Neither: autopick took ${res.autopickTookName} (${res.position}), which is ` +
                'neither the list head nor either configured position.',
        {
          ...res,
          preDraftListHead: players.name(headId),
          preDraftList: pre.draftList.map((id) => players.name(id)),
          roundRules: { roundId0: 'QB', roundId1: 'TE' },
          roundIdIndexing: indexing,
          roundStrategyBindsAutopick: binds,
          tookListHead: tookHead,
          tookAnExcludedPlayer: tookExcluded,
          exclusionsHonoured: !tookExcluded,
        },
        'warning',
      );
    },
  },

  {
    id: 'P2-live-queue-precedence',
    oq: 'OQ-DRAFT-14',
    title: 'Which list wins — pre-draft draftList or in-draft DRAFT_LIST?',
    question:
      'With a pre-draft list already stored, set a different live queue and let ' +
      'the clock expire. Which one does autopick consume?',
    risk: 'costs-pick',
    requires: { onTurn: true, after: ['P1-roundstrategy-vs-list'] },
    gates:
      'The central agent shape. Staging a full board pre-draft and refining a ' +
      'short queue live only works if the live list takes precedence.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const pre = ctx.findings.preDraft;
      const remainingPre = (pre?.draftList || []).filter((id) => !ctx.state.drafted.has(id));
      if (!remainingPre.length) return ctx.inconclusive('pre-draft list already exhausted');

      // A live entry deliberately distinct from anything in the pre-draft list.
      const live = deepPicks(ctx.state, 1, { from: 180, to: 260 })[0];
      if (!live) return ctx.inconclusive('no distinct live candidate');
      ctx.client.send(`DRAFT_LIST ${live.id}`);
      const echo = await ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
      await sleep(500);
      const suggestBefore = ctx.state.autosuggest;

      const res = await observeExpiry(ctx, 'P2');
      const tookLive = res.autopickTook === live.id;
      const tookPre = remainingPre.includes(res.autopickTook);

      return ctx.answered(
        tookLive
          ? 'The in-draft DRAFT_LIST takes precedence over the stored pre-draft draftList.'
          : tookPre
            ? 'The pre-draft draftList takes precedence over the live in-draft queue.'
            : `Neither list was consumed; autopick took ${res.autopickTookName}.`,
        {
          ...res,
          liveQueue: players.name(live.id),
          preDraftRemaining: remainingPre.map((id) => players.name(id)),
          autosuggestAfterLiveWrite: suggestBefore ? players.name(suggestBefore) : null,
          liveEcho: echo?.raw ?? null,
          livePreferred: tookLive,
        },
        'warning',
      );
    },
  },

  {
    id: 'P3-list-fallthrough',
    oq: 'OQ-DRAFT-04',
    title: 'Does autopick fall through past an exhausted list?',
    question:
      'With both the short pre-draft list and the live queue empty, does an ' +
      'expired clock still produce a pick, and is it ESPN\'s best available?',
    risk: 'costs-pick',
    requires: { onTurn: true, after: ['P2-live-queue-precedence'] },
    gates: 'Whether a rolling top-N queue is safe or needs a depth guarantee.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      ctx.client.send('DRAFT_LIST');
      await sleep(800);
      const suggest = ctx.state.autosuggest;
      const pre = ctx.findings.preDraft;
      const preLeft = (pre?.draftList || []).filter((id) => !ctx.state.drafted.has(id));

      const res = await observeExpiry(ctx, 'P3');
      return ctx.answered(
        res.autopickTook == null
          ? 'An exhausted list produced NO pick — the list is a hard limit, not a preference.'
          : `Autopick fell through and took ${res.autopickTookName}.`,
        {
          ...res,
          preDraftStillRemaining: preLeft.map((id) => players.name(id)),
          autosuggestBeforeExpiry: suggest ? players.name(suggest) : null,
          matchedAutosuggest: suggest === res.autopickTook,
        },
      );
    },
  },

  {
    id: 'P4-select-excluded-player',
    oq: 'new',
    title: 'Can we manually draft a player on our own exclusion list?',
    question:
      'Is excludedPlayerIds an autopick-only preference, or a hard block on the ' +
      'team even for a deliberate pick?',
    risk: 'costs-pick',
    requires: { onTurn: true, minRemainingMs: 30000, after: ['P1-roundstrategy-vs-list'] },
    gates: 'Whether the exclusion list is a safety rail the agent can rely on, or merely advisory.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('P4-select-excluded-player', 25000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const pre = ctx.findings.preDraft;
        const target = (pre?.excludedPlayerIds || []).find((id) => !ctx.state.drafted.has(id));
        if (!target) return ctx.inconclusive('all excluded players already drafted');

        const frames = ctx.client.collect((f) => ['SELECTED', 'ERROR'].includes(f.verb), 6000);
        ctx.client.send(`SELECT ${target}`);
        const seen = await frames;
        const landed = seen.some((f) => f.verb === 'SELECTED' && Number(f.args[1]) === target);

        return ctx.answered(
          landed
            ? 'Excluded players can still be drafted manually — the list is advisory, autopick-only.'
            : `The server refused: ${seen.filter((f) => f.verb === 'ERROR').map((f) => f.raw).join(' | ') || 'no frame'}`,
          {
            attempted: players.name(target),
            excludedList: (pre?.excludedPlayerIds || []).map((id) => players.name(id)),
            landed,
            frames: seen.map((f) => f.raw.slice(0, 140)),
          },
        );
      } finally {
        release();
      }
    },
  },

  {
    id: 'P5-positionstrategy-manual-limit',
    oq: 'new',
    title: 'Does positionStrategy block a manual pick?',
    question:
      'positionStrategy caps QB at 1. Once we hold a QB, is a second one refused ' +
      'or allowed?',
    risk: 'costs-pick',
    requires: { onTurn: true, minRemainingMs: 30000, minRound: 3 },
    gates: 'Whether positional limits are a server-side rail or a UI convention.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('P5-positionstrategy-manual-limit', 25000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const held = ctx.state.roster(ctx.state.myTeam).QB || 0;
        if (held < 1) return ctx.inconclusive(`no QB on roster yet (cap is 1, held ${held})`);
        const qb = players.load().ordered.find(
          (p) => p.pos === 'QB' && !ctx.state.drafted.has(p.id) && p.rank != null,
        );
        if (!qb) return ctx.inconclusive('no undrafted QB available');

        const frames = ctx.client.collect((f) => ['SELECTED', 'ERROR'].includes(f.verb), 6000);
        ctx.client.send(`SELECT ${qb.id}`);
        const seen = await frames;
        const landed = seen.some((f) => f.verb === 'SELECTED' && Number(f.args[1]) === qb.id);

        return ctx.answered(
          landed
            ? `A second QB was accepted despite positionStrategy maximum 1 — the cap does not bind manual picks.`
            : `Refused: ${seen.filter((f) => f.verb === 'ERROR').map((f) => f.raw).join(' | ') || 'no frame'}`,
          { qbHeldBefore: held, attempted: players.name(qb.id), landed, frames: seen.map((f) => f.raw.slice(0, 140)) },
        );
      } finally {
        release();
      }
    },
  },

  {
    id: 'P6-init-decode-corpus',
    oq: 'OQ-DRAFT-13',
    title: 'Capture INIT against a known board to solve its layout',
    question:
      'A cold client cannot recover mid-draft because INIT will not decode and ' +
      'REST is empty. Capture the blob alongside a board we already know.',
    risk: 'safe',
    requires: { offTurn: true, minPicks: 6, minRemainingMs: 25000 },
    gates: 'Whether the agent can be restarted mid-draft at all — an operational requirement.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      // The board as we know it from SELECTED frames — ground truth to solve against.
      const known = ctx.state.picks.map((p) => ({
        overall: p.overall, teamId: p.teamId, playerId: p.playerId, slot: p.slot,
      }));
      const gen = ctx.client.generation;
      ctx.client.dropForTest();
      const back = await ctx.waitFor(() => ctx.client.generation > gen && ctx.client.canWrite(), 45000);
      if (!back) return ctx.inconclusive('did not reconnect');
      const init = await ctx.client.expect((f) => f.verb === 'INIT', 10000)
        || ctx.state.lastInit;
      const blob = init?.args?.[0] ?? null;

      return ctx.answered(
        blob
          ? `Captured a ${blob.length}-char INIT against a known ${known.length}-pick board; layout to be solved offline.`
          : 'No INIT frame captured on reconnect.',
        { initBase64: blob, initLength: blob?.length ?? null, knownBoard: known },
      );
    },
  },

  // ───────────────────────── A. queue mechanics ─────────────────────────

  {
    id: 'A1-queue-echo',
    oq: 'OQ-DRAFT-11',
    title: 'Does DRAFT_LIST work from an independent socket client?',
    question:
      'An independent client writes the in-draft queue; does the server echo it ' +
      'and does AUTOSUGGEST move to the head?',
    risk: 'safe',
    requires: { offTurn: true },
    gates: 'The entire live design. If this fails nothing else matters.',
    async run(ctx) {
      const live = await ctx.live();
      if (!live.live) return ctx.inconclusive('socket not proved live', live);

      const before = ctx.state.autosuggest;
      const picks = deepPicks(ctx.state, 3);
      if (picks.length < 3) return ctx.inconclusive('not enough deep undrafted players');
      const ids = picks.map((p) => p.id);

      const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 8000);
      const suggest = ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 8000);
      ctx.state.queue = ids;
      ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);

      const echoFrame = await echo;
      const suggestFrame = await suggest;

      ctx.findings.queueBaseline = {
        echoed: Boolean(echoFrame),
        suggestMoved: suggestFrame ? Number(suggestFrame.args[0]) === ids[0] : false,
      };

      const evidence = {
        rttMs: live.rttMs,
        wrote: ids.map((id) => players.name(id)),
        echo: echoFrame?.raw?.slice(0, 200) ?? null,
        echoMatchesWrite: echoFrame ? echoFrame.args.map(Number).join(',') === ids.join(',') : null,
        autosuggestBefore: before ? players.name(before) : null,
        autosuggestAfter: suggestFrame ? players.name(suggestFrame.args[0]) : null,
        autosuggestIsQueueHead: suggestFrame ? Number(suggestFrame.args[0]) === ids[0] : false,
      };

      if (echoFrame || evidence.autosuggestIsQueueHead) {
        return ctx.answered(
          'Yes. An independent client can write the in-draft queue and the server ' +
          'acknowledges it.',
          evidence,
        );
      }
      return ctx.answered(
        'No. The write produced neither an echo nor an AUTOSUGGEST change on a ' +
        'socket proved live immediately beforehand.',
        evidence,
        'negative',
      );
    },
  },

  {
    id: 'A2-queue-on-clock',
    oq: 'OQ-DRAFT-12',
    title: 'Can the queue be written while our team is on the clock?',
    question:
      'The UI replaces "Queue" with "Pick" during our turn. Is that a server rule ' +
      'or a cosmetic one?',
    risk: 'safe',
    requires: { onTurn: true, minRemainingMs: 35000, after: ['A1-queue-echo'] },
    gates: 'Whether every queue write must land before our turn starts.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('A2-queue-on-clock', 20000);
      try {
        const live = await ctx.live();
        if (!live.live) return ctx.inconclusive('socket not proved live', live);

        const picks = deepPicks(ctx.state, 3, { from: 150, to: 400 });
        if (picks.length < 3) return ctx.inconclusive('not enough deep undrafted players');
        const ids = picks.map((p) => p.id);

        const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 8000);
        const suggest = ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 8000);
        ctx.state.queue = ids;
        ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
        const echoFrame = await echo;
        const suggestFrame = await suggest;

        const base = ctx.findings.queueBaseline || {};
        const evidence = {
          onClockTeam: ctx.state.onClock?.teamId,
          remainingMsAtWrite: ctx.state.remainingMs(),
          wrote: ids.map((id) => players.name(id)),
          echo: echoFrame?.raw?.slice(0, 200) ?? null,
          autosuggestAfter: suggestFrame ? players.name(suggestFrame.args[0]) : null,
          offTurnBaseline: base,
        };

        const worked = Boolean(echoFrame) ||
          (suggestFrame && Number(suggestFrame.args[0]) === ids[0]);
        return ctx.answered(
          worked
            ? 'Yes. The queue accepts writes while our team is on the clock; the UI ' +
              'restriction is cosmetic.'
            : 'No. A write identical in form to the off-turn baseline was not ' +
              'acknowledged while on the clock.',
          evidence,
          worked ? 'positive' : 'negative',
        );
      } finally {
        release();
      }
    },
  },

  {
    id: 'A3-queue-persistence-reconnect',
    oq: 'new',
    title: 'Does the queue survive a reconnect?',
    question:
      'Is the in-draft queue per-connection state or per-team server state? ' +
      'Determines whether a dropped socket silently discards the agent\'s plan.',
    risk: 'safe',
    requires: { offTurn: true, minPicks: 2, after: ['A1-queue-echo'] },
    gates: 'Whether reconnection must re-send the queue. A resilience requirement.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');

      const picks = deepPicks(ctx.state, 3, { from: 200, to: 400 });
      if (picks.length < 3) return ctx.inconclusive('not enough deep undrafted players');
      const ids = picks.map((p) => p.id);

      ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
      await ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
      await sleep(500);
      const beforeSuggest = ctx.state.autosuggest;

      const gen = ctx.client.generation;
      const droppedAt = Date.now();
      ctx.client.dropForTest();
      const reopened = await ctx.waitFor(() => ctx.client.generation > gen && ctx.client.connected, 45000);
      if (!reopened) return ctx.inconclusive('did not reconnect within 45s');
      const reconnectMs = Date.now() - droppedAt;

      const live2 = await ctx.live();
      if (!live2.live) return ctx.inconclusive('reconnected socket not live', live2);
      await sleep(2000);

      const afterSuggest = ctx.state.autosuggest;
      const persisted = afterSuggest === ids[0];

      return ctx.answered(
        persisted
          ? 'The queue is server-side per-team state — it survived a reconnect.'
          : 'The queue did not survive a reconnect; AUTOSUGGEST reverted. A ' +
            'reconnecting agent must re-send its queue.',
        {
          reconnectMs,
          queueHead: players.name(ids[0]),
          autosuggestBeforeDrop: beforeSuggest ? players.name(beforeSuggest) : null,
          autosuggestAfterReconnect: afterSuggest ? players.name(afterSuggest) : null,
          picksMissedDuringGap: null,
        },
        persisted ? 'positive' : 'negative',
      );
    },
  },

  {
    id: 'A4-queue-clear',
    oq: 'new',
    title: 'How is the queue cleared?',
    question: 'Does an argument-less DRAFT_LIST empty the queue, and what does AUTOSUGGEST fall back to?',
    risk: 'safe',
    requires: { offTurn: true, after: ['A1-queue-echo'] },
    gates: 'Whether the agent can retract a plan it no longer wants executed.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const seed = deepPicks(ctx.state, 2, { from: 250, to: 400 });
      if (!seed.length) return ctx.inconclusive('no deep undrafted players');

      ctx.client.send(`DRAFT_LIST ${seed.map((p) => p.id).join(' ')}`);
      await ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
      await sleep(400);
      const seeded = ctx.state.autosuggest;

      const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
      const suggest = ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 6000);
      ctx.client.send('DRAFT_LIST');
      const echoFrame = await echo;
      const suggestFrame = await suggest;
      ctx.state.queue = [];

      const best = players.bestAvailable(ctx.state.drafted);
      const revertedToBest = suggestFrame && Number(suggestFrame.args[0]) === best?.id;

      return ctx.answered(
        echoFrame || suggestFrame
          ? `An empty DRAFT_LIST is accepted; AUTOSUGGEST ${revertedToBest ? 'reverted to best available' : 'moved'}.`
          : 'An argument-less DRAFT_LIST produced no response.',
        {
          seededSuggest: seeded ? players.name(seeded) : null,
          echo: echoFrame?.raw ?? null,
          suggestAfterClear: suggestFrame ? players.name(suggestFrame.args[0]) : null,
          bestAvailable: best ? players.name(best.id) : null,
          revertedToBestAvailable: Boolean(revertedToBest),
        },
      );
    },
  },

  {
    id: 'A5-queue-capacity',
    oq: 'new',
    title: 'How long may the queue be?',
    question: 'Is there a server-side cap on DRAFT_LIST length, and does it truncate or reject?',
    risk: 'safe',
    requires: { offTurn: true, after: ['A1-queue-echo'] },
    gates: 'Whether a full-board plan can be staged in one write or must be maintained in a rolling window.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const ids = players.load().ordered
        .filter((p) => !ctx.state.drafted.has(p.id) && p.rank != null)
        .slice(0, 250)
        .map((p) => p.id);
      if (ids.length < 50) return ctx.inconclusive('board too shallow to test capacity');

      const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 10000);
      ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
      const echoFrame = await echo;
      ctx.state.queue = ids;

      const echoed = echoFrame ? echoFrame.args.length : null;
      return ctx.answered(
        echoFrame
          ? echoed === ids.length
            ? `Accepted in full at ${ids.length} entries — no cap found at this size.`
            : `Truncated: wrote ${ids.length}, echoed ${echoed}.`
          : `A ${ids.length}-entry write produced no echo, where short writes do.`,
        { wrote: ids.length, echoed, frameBytes: echoFrame?.raw?.length ?? null },
      );
    },
  },

  {
    id: 'A6-queue-invalid-id',
    oq: 'new',
    title: 'Does the queue validate player ids?',
    question: 'What happens to a nonexistent playerId in DRAFT_LIST — dropped, kept, or write rejected?',
    risk: 'safe',
    requires: { offTurn: true, after: ['A1-queue-echo'] },
    gates: 'Whether the agent must validate ids locally or can rely on the server.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const good = deepPicks(ctx.state, 2, { from: 150, to: 400 });
      if (good.length < 2) return ctx.inconclusive('not enough deep undrafted players');
      const bogus = 999999999;
      const ids = [bogus, ...good.map((p) => p.id)];

      const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 8000);
      const suggest = ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 8000);
      ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
      const echoFrame = await echo;
      const suggestFrame = await suggest;

      const echoedIds = echoFrame ? echoFrame.args.map(Number) : null;
      return ctx.answered(
        !echoFrame
          ? 'A queue containing an invalid id produced no echo — likely rejected wholesale.'
          : echoedIds.includes(bogus)
            ? 'The server stores invalid ids without validation.'
            : 'The server drops invalid ids and stores the remainder.',
        {
          wrote: ids,
          echoed: echoedIds,
          bogusKept: echoedIds ? echoedIds.includes(bogus) : null,
          autosuggestAfter: suggestFrame ? players.name(suggestFrame.args[0]) : null,
        },
      );
    },
  },

  {
    id: 'A7-queue-drafted-player',
    oq: 'OQ-DRAFT-07',
    title: 'Does the server prune already-drafted players from the queue?',
    question:
      'Writing a queue whose head is already off the board: does the echo keep him, ' +
      'and where does AUTOSUGGEST point?',
    risk: 'safe',
    requires: { offTurn: true, minPicks: 3, after: ['A1-queue-echo'] },
    gates: 'How urgently the agent must prune — a correctness requirement or an optimisation.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const takenId = ctx.state.picks[0]?.playerId;
      if (!takenId) return ctx.inconclusive('no completed picks to reuse');
      const fresh = deepPicks(ctx.state, 2, { from: 150, to: 400 });
      if (fresh.length < 2) return ctx.inconclusive('not enough deep undrafted players');
      const ids = [takenId, ...fresh.map((p) => p.id)];

      const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 8000);
      const suggest = ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 8000);
      ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
      const echoFrame = await echo;
      const suggestFrame = await suggest;

      const echoedIds = echoFrame ? echoFrame.args.map(Number) : null;
      const suggestId = suggestFrame ? Number(suggestFrame.args[0]) : null;
      ctx.findings.staleQueueHeadAccepted = echoedIds ? echoedIds.includes(takenId) : null;

      return ctx.answered(
        echoedIds == null
          ? 'No echo for a queue headed by a drafted player.'
          : echoedIds.includes(takenId)
            ? `The server stores a drafted player in the queue without pruning; ` +
              `AUTOSUGGEST points at ${suggestId === takenId ? 'him anyway' : 'the next entry'}.`
            : 'The server prunes drafted players from the queue on write.',
        {
          staleHead: players.name(takenId),
          wrote: ids,
          echoed: echoedIds,
          stalePrunedByServer: echoedIds ? !echoedIds.includes(takenId) : null,
          autosuggestAfter: suggestId ? players.name(suggestId) : null,
          autosuggestSkippedStale: suggestId != null ? suggestId !== takenId : null,
        },
      );
    },
  },

  {
    id: 'A8-queue-dst',
    oq: 'new',
    title: 'Are D/ST negative ids valid queue entries?',
    question: 'SELECT takes negative ids for defences. Does DRAFT_LIST accept them too?',
    risk: 'safe',
    requires: { offTurn: true, after: ['A1-queue-echo'] },
    gates: 'Whether a complete board including defences can be staged in one mechanism.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const dst = players.load().ordered.find(
        (p) => p.pos === 'DST' && !ctx.state.drafted.has(p.id),
      );
      const fresh = deepPicks(ctx.state, 1, { from: 150, to: 400 })[0];
      if (!dst || !fresh) return ctx.inconclusive('no D/ST or filler available in the index');

      // Defences appear in the index under a positive id but travel negative
      // on the wire; test the wire form.
      const wireId = -Math.abs(dst.id);
      const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 8000);
      ctx.client.send(`DRAFT_LIST ${wireId} ${fresh.id}`);
      const echoFrame = await echo;
      const echoedIds = echoFrame ? echoFrame.args.map(Number) : null;

      return ctx.answered(
        !echoFrame
          ? 'A queue containing a negative D/ST id produced no echo.'
          : echoedIds.includes(wireId)
            ? 'Negative D/ST ids are accepted in the queue as written.'
            : 'The negative D/ST id was dropped from the stored queue.',
        { wrote: [wireId, fresh.id], echoed: echoedIds, dstIndexId: dst.id, dstName: dst.name },
      );
    },
  },

  {
    id: 'A9-queue-survives-own-pick',
    oq: 'new',
    title: 'Does making a pick disturb the queue?',
    question:
      'After we SELECT a player who is not in our queue, is the queue still intact?',
    risk: 'safe',
    requires: { onTurn: true, minRemainingMs: 30000, after: ['A1-queue-echo'] },
    gates: 'Whether the queue must be rewritten after every pick.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('A9-queue-survives-own-pick', 25000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const queued = deepPicks(ctx.state, 3, { from: 200, to: 400 });
        if (queued.length < 3) return ctx.inconclusive('not enough deep undrafted players');
        const ids = queued.map((p) => p.id);

        ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
        await ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
        await sleep(400);
        const before = ctx.state.autosuggest;

        // Pick someone deliberately not in the queue.
        const target = ctx.ctl.choosePlayer(ctx.state.myTeam, { skip: new Set(ids) });
        const res = await ctx.ctl.makePick({ playerId: target.id, reason: 'A9' });
        if (!res.ok) return ctx.inconclusive('our pick did not land', res);

        const suggest = await ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 6000);
        await sleep(800);
        const after = suggest ? Number(suggest.args[0]) : ctx.state.autosuggest;

        return ctx.answered(
          after === ids[0]
            ? 'The queue is unaffected by our own pick — the head is unchanged.'
            : 'The queue changed after our pick.',
          {
            queueHead: players.name(ids[0]),
            pickedInstead: players.name(target.id),
            autosuggestBefore: before ? players.name(before) : null,
            autosuggestAfter: after ? players.name(after) : null,
            intact: after === ids[0],
          },
        );
      } finally {
        release();
      }
    },
  },

  // ───────────────────────── B. pick mechanics ──────────────────────────

  {
    id: 'B1-select-out-of-turn',
    oq: 'new',
    title: 'What does the server do with a SELECT out of turn?',
    question:
      'No error frame has ever been observed from this protocol. Does an illegal ' +
      'pick produce one, or silence?',
    risk: 'safe',
    requires: { offTurn: true, minRemainingMs: 20000 },
    gates: 'Whether the agent can distinguish rejection from packet loss. Bears directly on FR-WRITE-010.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const target = deepPicks(ctx.state, 1, { from: 300, to: 500 })[0];
      if (!target) return ctx.inconclusive('no deep undrafted player available');

      const onClockTeam = ctx.state.onClock?.teamId;
      const frames = ctx.client.collect(
        (f) => !['CLOCK', 'PONG'].includes(f.verb),
        6000,
      );
      ctx.client.send(`SELECT ${target.id}`);
      const seen = await frames;
      const stillAvailable = !ctx.state.drafted.has(target.id);

      return ctx.answered(
        seen.length === 0
          ? 'Silence. An out-of-turn SELECT produces no frame of any kind — a ' +
            'rejection is indistinguishable from a dropped write.'
          : `The server responded with: ${seen.map((f) => f.verb).join(', ')}.`,
        {
          onClockTeam,
          attempted: players.name(target.id),
          framesWithin6s: seen.map((f) => f.raw.slice(0, 120)),
          playerStillAvailable: stillAvailable,
          errorFrameObserved: seen.some((f) => /ERR|ERROR|INVALID|DENIED/i.test(f.verb)),
        },
      );
    },
  },

  {
    id: 'B2-select-already-drafted',
    oq: 'new',
    title: 'What does the server do with a SELECT of a drafted player?',
    question: 'Does an unavailable player produce an error, silence, or a substitution?',
    risk: 'safe',
    requires: { onTurn: true, minRemainingMs: 40000, minPicks: 3 },
    gates: 'Whether a stale board can cost the agent its pick.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('B2-select-already-drafted', 25000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const taken = ctx.state.picks[0]?.playerId;
        if (!taken) return ctx.inconclusive('no completed picks to reuse');

        const frames = ctx.client.collect((f) => !['CLOCK', 'PONG'].includes(f.verb), 5000);
        ctx.client.send(`SELECT ${taken}`);
        const seen = await frames;
        const stillOurTurn = ctx.state.isMyTurn;

        return ctx.answered(
          seen.length === 0
            ? 'Silence, and our turn continues. An unavailable pick is dropped ' +
              'without acknowledgement.'
            : `The server responded with: ${seen.map((f) => f.verb).join(', ')}.`,
          {
            attempted: players.name(taken),
            framesWithin5s: seen.map((f) => f.raw.slice(0, 120)),
            stillOurTurnAfter: stillOurTurn,
            errorFrameObserved: seen.some((f) => /ERR|ERROR|INVALID|DENIED/i.test(f.verb)),
          },
        );
      } finally {
        release();
      }
    },
  },

  {
    id: 'B3-double-select',
    oq: 'new',
    title: 'What happens when two SELECTs are sent back to back?',
    question:
      'If the agent retries a pick it believes was lost, can it accidentally spend ' +
      'the next round\'s pick too?',
    risk: 'costs-pick',
    requires: { onTurn: true, minRemainingMs: 45000, mockOnly: true },
    gates: 'Whether retry-on-silence is a safe recovery strategy. Directly FR-WRITE-010.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('B3-double-select', 30000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const a = ctx.ctl.choosePlayer();
        const b = ctx.ctl.choosePlayer(ctx.state.myTeam, { skip: new Set([a.id]) });
        if (!a || !b) return ctx.inconclusive('no candidates');

        const collected = ctx.client.collect((f) => f.verb === 'SELECTED', 8000);
        ctx.client.send(`SELECT ${a.id}`);
        ctx.client.send(`SELECT ${b.id}`);
        const seen = await collected;

        const landedA = seen.some((f) => Number(f.args[1]) === a.id);
        const landedB = seen.some((f) => Number(f.args[1]) === b.id);

        return ctx.answered(
          landedA && landedB
            ? 'Both SELECTs landed. A blind retry can spend a future pick — retry ' +
              'must be gated on turn state, not on silence.'
            : landedA
              ? 'Only the first landed; the second was dropped once the turn passed.'
              : 'Neither landed as expected.',
          {
            first: players.name(a.id), second: players.name(b.id),
            landedFirst: landedA, landedSecond: landedB,
            selectedFrames: seen.map((f) => f.raw),
          },
          landedA && landedB ? 'warning' : 'positive',
        );
      } finally {
        release();
      }
    },
  },

  {
    id: 'B4-roster-limit',
    oq: 'OQ-DRAFT-03',
    title: 'Are roster limits enforced on a manual SELECT?',
    question:
      'Does the server refuse a pick that would exceed positional limits, or is ' +
      'that a UI-side rule only?',
    risk: 'costs-pick',
    requires: { onTurn: true, minRound: 8, minRemainingMs: 45000, mockOnly: true },
    gates: 'Whether the agent needs its own legality model or can lean on the server.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('B4-roster-limit', 30000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const roster = ctx.state.roster(ctx.state.myTeam);
        // Pile onto whichever position we already hold most of.
        const heaviest = Object.entries(roster).sort((a, b) => b[1] - a[1])[0];
        if (!heaviest) return ctx.inconclusive('empty roster');
        const [pos, count] = heaviest;
        const target = players.load().ordered.find(
          (p) => p.pos === pos && !ctx.state.drafted.has(p.id) && p.rank != null,
        );
        if (!target) return ctx.inconclusive(`no undrafted ${pos} left`);

        const frames = ctx.client.collect((f) => !['CLOCK', 'PONG'].includes(f.verb), 6000);
        ctx.client.send(`SELECT ${target.id}`);
        const seen = await frames;
        const landed = seen.some((f) => f.verb === 'SELECTED' && Number(f.args[1]) === target.id);

        return ctx.answered(
          landed
            ? `Accepted. Taking a ${count + 1}th ${pos} was allowed, so positional ` +
              'limits are not enforced on manual picks at this depth.'
            : `Refused. A ${count + 1}th ${pos} did not land.`,
          {
            position: pos, alreadyHeld: count, attempted: players.name(target.id),
            landed, frames: seen.map((f) => f.raw.slice(0, 120)),
          },
        );
      } finally {
        release();
      }
    },
  },

  // ───────────────────────── C. autopick state ──────────────────────────

  {
    id: 'C1-autodraft-toggle',
    oq: 'new',
    title: 'What does the AUTODRAFT toggle echo look like?',
    question:
      'Can the agent read its own autopick flag back off the wire, which is the ' +
      'only way to detect the dangerous state?',
    risk: 'safe',
    requires: { offTurn: true, minRemainingMs: 30000 },
    gates: 'Detection of the irreversible-for-others autopick flip.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const onEcho = ctx.client.expect((f) => f.verb === 'AUTODRAFT', 6000);
      ctx.client.send('AUTODRAFT true');
      const on = await onEcho;
      await sleep(600);
      const offEcho = ctx.client.expect((f) => f.verb === 'AUTODRAFT', 6000);
      ctx.client.send('AUTODRAFT false');
      const off = await offEcho;
      ctx.ctl.intendedAutodraft = false;

      return ctx.answered(
        on || off
          ? 'The toggle is echoed, so autopick state is readable from the socket.'
          : 'No echo for either toggle — autopick state is not observable this way.',
        {
          onEcho: on?.raw ?? null,
          offEcho: off?.raw ?? null,
          echoCarriesTeamId: on ? on.args.length >= 2 : null,
        },
      );
    },
  },

  {
    id: 'C2-miss-flips-autodraft',
    oq: 'new',
    title: 'Does a missed pick flip autopick on for the rest of the draft?',
    question:
      'Letting our own clock expire: is autopick latched on afterwards, and does ' +
      'AUTODRAFT false restore manual control?',
    risk: 'costs-pick',
    requires: { onTurn: true, minRound: 4, mockOnly: true, after: ['A1-queue-echo', 'C1-autodraft-toggle'] },
    gates:
      'The single most dangerous state in the whole design. For another team this ' +
      'is not undoable from our socket, so the recovery path must be proved on ours.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');

      // Stage a distinctive queue so we also learn what autopick consumes, and
      // put a drafted player at the head to settle OQ-DRAFT-07 in the same shot.
      const stale = ctx.state.picks[0]?.playerId ?? null;
      const fresh = deepPicks(ctx.state, 2, { from: 150, to: 400 });
      if (fresh.length < 2) return ctx.inconclusive('not enough deep undrafted players');
      const ids = stale ? [stale, ...fresh.map((p) => p.id)] : fresh.map((p) => p.id);
      ctx.client.send(`DRAFT_LIST ${ids.join(' ')}`);
      await ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);

      ctx.ctl.allowExpiry();
      const remaining = ctx.state.remainingMs();
      const collected = ctx.client.collect(
        (f) => ['SELECTED', 'AUTODRAFT', 'AUTOSUGGEST'].includes(f.verb),
        Math.min(remaining + 20000, 130000),
      );
      const seen = await collected;

      const ourPick = seen.find((f) => f.verb === 'SELECTED' && Number(f.args[0]) === ctx.state.myTeam);
      const autoFrame = seen.find((f) => f.verb === 'AUTODRAFT');
      const pickedId = ourPick ? Number(ourPick.args[1]) : null;

      // Restore manual control regardless of what we saw.
      const restore = ctx.client.expect((f) => f.verb === 'AUTODRAFT', 5000);
      ctx.client.send('AUTODRAFT false');
      const restored = await restore;
      ctx.ctl.intendedAutodraft = false;

      return ctx.answered(
        [
          ourPick ? `Expiry produced a pick: ${players.name(pickedId)}.` : 'Expiry produced no pick for us.',
          autoFrame ? `An AUTODRAFT frame followed: ${autoFrame.raw}.` : 'No AUTODRAFT frame followed the miss.',
          restored ? 'AUTODRAFT false was echoed, so manual control is recoverable for our own team.' : 'AUTODRAFT false was not echoed.',
        ].join(' '),
        {
          queueWritten: ids.map((id) => players.name(id)),
          staleHead: stale ? players.name(stale) : null,
          autopickTook: pickedId ? players.name(pickedId) : null,
          autopickTookQueueHead: pickedId != null && pickedId === ids[0],
          autopickSkippedStaleHead: stale != null && pickedId != null && pickedId !== stale,
          autodraftFrameAfterMiss: autoFrame?.raw ?? null,
          restoreEcho: restored?.raw ?? null,
        },
        'warning',
      );
    },
  },

  {
    id: 'C3-autodraft-visibility-rest',
    oq: 'new',
    title: 'Can another team\'s autopick flag be read at all?',
    question:
      'The AUTODRAFT client verb carries no teamId, so another team\'s flip looks ' +
      'unrecoverable. Is the state at least observable through REST mid-draft?',
    risk: 'safe',
    requires: { any: true, minPicks: 4 },
    gates: 'Whether the agent can detect that a league-mate has been latched into autopick.',
    async run(ctx) {
      const views = ['mDraftDetail', 'draftInit', 'mTeam'];
      const out = {};
      for (const view of views) {
        try {
          const res = await ctx.rest(`?view=${view}`);
          const json = res.json;
          const teams = json?.teams || json?.draftDetail?.teams || [];
          out[view] = {
            status: res.status,
            teamCount: Array.isArray(teams) ? teams.length : null,
            autoFlagKeys: Array.isArray(teams) && teams.length
              ? Object.keys(teams[0]).filter((k) => /auto|draft/i.test(k))
              : [],
            sample: Array.isArray(teams) && teams.length
              ? Object.fromEntries(Object.entries(teams[0]).filter(([k]) => /auto|draft/i.test(k)))
              : null,
          };
        } catch (err) {
          out[view] = { error: String(err.message || err) };
        }
      }
      const found = Object.values(out).some((v) => v.autoFlagKeys && v.autoFlagKeys.length);
      return ctx.answered(
        found
          ? 'Draft-related team flags are present in at least one REST view mid-draft.'
          : 'No per-team autopick flag was found in any REST view during the draft.',
        out,
        found ? 'positive' : 'negative',
      );
    },
  },

  // ─────────────────────── D. commissioner verbs ────────────────────────

  {
    id: 'D1-pause-resume',
    oq: 'new',
    title: 'Does PAUSE stop the clock, and does resuming restore or reset it?',
    question:
      'If the clock resumes where it stopped, pausing is a way to buy the agent ' +
      'thinking time. If it resets, it is a way to buy a lot more.',
    risk: 'disruptive',
    requires: { offTurn: true, lm: true, minRemainingMs: 40000 },
    gates: 'Whether an agent that needs more than one pick-clock of reasoning has any legal way to get it.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const beforeMs = ctx.state.remainingMs();

      const paused = ctx.client.expect((f) => f.verb === 'STATE', 5000);
      ctx.client.send('PAUSE 1');
      const pausedFrame = await paused;

      const duringPause = await ctx.client.collect((f) => f.verb === 'CLOCK', 6000);
      const resumed = ctx.client.expect((f) => f.verb === 'STATE', 5000);
      ctx.client.send('PAUSE 0');
      const resumedFrame = await resumed;
      const firstClockAfter = await ctx.client.expect((f) => f.verb === 'CLOCK', 8000);
      const afterMs = firstClockAfter ? Number(firstClockAfter.args[1]) : null;

      const elapsed = 6000;
      const restored = afterMs != null && beforeMs != null && Math.abs(afterMs - beforeMs) < 4000;

      return ctx.answered(
        !pausedFrame
          ? 'PAUSE 1 was not acknowledged — commissioner verbs may be unavailable here.'
          : `Clock ticks during pause: ${duringPause.length}. On resume the clock ` +
            `${restored ? 'continued from where it stopped' : 'did not match the pre-pause value'}.`,
        {
          remainingBeforePauseMs: beforeMs,
          pauseStateFrame: pausedFrame?.raw ?? null,
          clockFramesDuringPause: duringPause.length,
          resumeStateFrame: resumedFrame?.raw ?? null,
          firstRemainingAfterResumeMs: afterMs,
          pausedForMs: elapsed,
          clockPreservedAcrossPause: restored,
        },
      );
    },
  },

  {
    id: 'D2-pause-on-our-clock',
    oq: 'new',
    title: 'Can we pause our own pick clock?',
    question: 'The practical form of D1 — buying time on the turn that actually matters.',
    risk: 'disruptive',
    requires: { onTurn: true, lm: true, minRemainingMs: 40000, after: ['D1-pause-resume'] },
    gates: 'Whether a slow reasoning step is survivable inside a live draft.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('D2-pause-on-our-clock', 40000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const before = ctx.state.remainingMs();
        ctx.client.send('PAUSE 1');
        const pausedFrame = await ctx.client.expect((f) => f.verb === 'STATE', 5000);
        const ticks = await ctx.client.collect((f) => f.verb === 'CLOCK', 8000);
        ctx.client.send('PAUSE 0');
        await ctx.client.expect((f) => f.verb === 'STATE', 5000);
        const after = await ctx.client.expect((f) => f.verb === 'CLOCK', 8000);
        const afterMs = after ? Number(after.args[1]) : ctx.state.remainingMs();

        return ctx.answered(
          pausedFrame
            ? `Our own clock ${ticks.length === 0 ? 'stops' : 'keeps ticking'} while paused; ` +
              `${8000 - Math.max(0, before - afterMs) > 4000 ? 'the paused interval was not deducted' : 'the paused interval was deducted'}.`
            : 'PAUSE 1 was not acknowledged during our own turn.',
          {
            remainingBeforeMs: before,
            clockFramesDuringPause: ticks.length,
            remainingAfterMs: afterMs,
            wallClockPausedMs: 8000,
            timeRecoveredMs: afterMs != null && before != null ? afterMs - (before - 8000) : null,
          },
        );
      } finally {
        release();
      }
    },
  },

  {
    id: 'D3-undo',
    oq: 'new',
    title: 'What does UNDO actually do?',
    question:
      'Does the player return to the pool, does the turn revert, and is the queue ' +
      'affected? An agent that mis-picks needs to know whether recovery exists.',
    risk: 'disruptive',
    requires: { offTurn: true, lm: true, minPicks: 5, mockOnly: true },
    gates: 'Whether a bad automated pick is recoverable at all.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const last = ctx.state.picks[ctx.state.picks.length - 1];
      if (!last) return ctx.inconclusive('no picks yet');

      // Last run this was sent while running and returned
      // `This command cannot be executed while the draft is in the current
      // state.` — UNDO requires a paused draft, exactly as ASSIGN does.
      ctx.client.send('PAUSE 1');
      await ctx.client.expect((f) => f.verb === 'STATE', 4000);
      const frames = ctx.client.collect((f) => !['CLOCK', 'PONG'].includes(f.verb), 8000);
      ctx.client.send(`UNDO ${last.overall}`);
      const seen = await frames;
      ctx.client.send('PAUSE 0');
      await ctx.client.expect((f) => f.verb === 'STATE', 4000);

      const undone = seen.some((f) => f.verb === 'UNDONE');
      const backInPool = !ctx.state.drafted.has(last.playerId);
      const reselecting = seen.find((f) => f.verb === 'SELECTING');

      return ctx.answered(
        undone
          ? `UNDO reverses pick ${last.overall}; the player is ${backInPool ? 'back in the pool' : 'still marked drafted'} ` +
            `and the clock ${reselecting ? `returned to team ${reselecting.args[0]}` : 'did not visibly revert'}.`
          : 'UNDO produced no UNDONE frame.',
        {
          undonePick: { overall: last.overall, team: last.teamId, player: players.name(last.playerId) },
          frames: seen.map((f) => f.raw.slice(0, 120)),
          playerReturnedToPool: backInPool,
          clockRevertedTo: reselecting?.args[0] ?? null,
        },
        'warning',
      );
    },
  },

  {
    id: 'D4-set-verb',
    oq: 'new',
    title: 'What does the SET verb control?',
    question:
      'SET 3 <n> and SET 4 <a> <b> were captured without meaning. If SET 3 is the ' +
      'pick clock, the agent can legally widen its own reasoning window.',
    risk: 'disruptive',
    requires: { offTurn: true, lm: true, mockOnly: true, minPicks: 2 },
    gates: 'A settings surface the agent may or may not be allowed to touch.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const baseTotal = ctx.state.onClock?.totalMs ?? null;
      const probe = 45000;

      const frames = ctx.client.collect((f) => !['CLOCK', 'PONG'].includes(f.verb), 6000);
      ctx.client.send(`SET 3 ${probe}`);
      const seen = await frames;

      // The next SELECTING carries the clock the server actually intends.
      const nextTurn = await ctx.client.expect((f) => f.verb === 'SELECTING', 120000);
      const newTotal = nextTurn ? Number(nextTurn.args[1]) : null;

      const changed = newTotal != null && baseTotal != null && newTotal !== baseTotal;
      return ctx.answered(
        changed
          ? `SET 3 changes the per-pick clock: ${baseTotal}ms -> ${newTotal}ms (asked for ${probe}).`
          : `SET 3 did not change the per-pick clock (still ${newTotal}ms).`,
        {
          echoFrames: seen.map((f) => f.raw.slice(0, 120)),
          clockBeforeMs: baseTotal, requestedMs: probe, clockAfterMs: newTotal,
          isPickClock: changed,
        },
      );
    },
  },

  {
    id: 'D5-assign-self',
    oq: 'new',
    title: 'Does ASSIGN work on our own team?',
    question: 'Is ASSIGN a superset of SELECT, and does it record differently?',
    risk: 'costs-pick',
    requires: { onTurn: true, lm: true, minRemainingMs: 40000, mockOnly: true },
    gates: 'Whether one verb can drive every team including ours, simplifying the driver.',
    async run(ctx) {
      const release = ctx.ctl.holdPick('D5-assign-self', 25000);
      try {
        if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
        const target = ctx.ctl.choosePlayer();
        if (!target) return ctx.inconclusive('no candidate');
        // ASSIGN requires a paused draft; last run this was tested unpaused and
        // the negative result measured nothing but that.
        ctx.client.send('PAUSE 1');
        await ctx.client.expect((f) => f.verb === 'STATE', 4000);
        const frames = ctx.client.collect((f) => ['SELECTED', 'ERROR'].includes(f.verb), 6000);
        ctx.client.send(`ASSIGN ${ctx.state.myTeam} ${target.id}`);
        const seen = await frames;
        ctx.client.send('PAUSE 0');
        await ctx.client.expect((f) => f.verb === 'STATE', 4000);

        const frame = seen.find((f) => f.verb === 'SELECTED' && Number(f.args[1]) === target.id);
        ctx.findings.assignSelfWorks = Boolean(frame);
        return ctx.answered(
          frame
            ? 'ASSIGN accepts our own team, so a single verb can drive every seat.'
            : `ASSIGN on our own team was refused: ${seen.filter((f) => f.verb === 'ERROR').map((f) => f.raw).join(' | ') || 'no frame'}`,
          {
            attempted: players.name(target.id),
            testedWhilePaused: true,
            frames: seen.map((f) => f.raw.slice(0, 140)),
          },
        );
      } finally {
        release();
      }
    },
  },

  // ───────────────────────── E. transport ───────────────────────────────

  {
    id: 'E1-http-fallback-observable',
    oq: 'new',
    title: 'Is an HTTP-fallback write observable on the socket?',
    question:
      'HTTP verbs return empty bodies, which makes them unverifiable alone (§6.2). ' +
      'Does the same write echo on a concurrently held socket?',
    risk: 'safe',
    requires: { offTurn: true, after: ['A1-queue-echo'] },
    gates: 'Whether the documented fallback path is usable under FR-WRITE-010 or merely present.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const picks = deepPicks(ctx.state, 2, { from: 250, to: 450 });
      if (picks.length < 2) return ctx.inconclusive('not enough deep undrafted players');
      const ids = picks.map((p) => p.id);

      // Last run passed the whole id list as a single argument and got
      // `Invalid arguments for command.` — that measured my encoding, not
      // ESPN. Try both plausible encodings and report which the server accepts.
      const attempts = [];
      for (const [label, args] of [
        ['one-arg-per-id', ids.map(String)],
        ['single-joined-arg', [ids.join(' ')]],
      ]) {
        const echo = ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
        const suggest = ctx.client.expect((f) => f.verb === 'AUTOSUGGEST', 6000);
        const res = await ctx.client.sendHttp('DRAFT_LIST', args);
        const echoFrame = await echo;
        const suggestFrame = await suggest;
        attempts.push({
          encoding: label,
          httpStatus: res.status,
          httpBody: res.body.slice(0, 200),
          bodyIsError: /^ERROR/.test(res.body.trim()),
          socketEcho: echoFrame?.raw?.slice(0, 160) ?? null,
          autosuggestAfter: suggestFrame ? players.name(suggestFrame.args[0]) : null,
          accepted: Boolean(echoFrame) || Boolean(suggestFrame),
        });
        if (attempts[attempts.length - 1].accepted) break;
        await sleep(500);
      }

      const winner = attempts.find((a) => a.accepted);
      return ctx.answered(
        winner
          ? `An HTTP write is echoed on the socket (encoding: ${winner.encoding}), so the ` +
            'fallback becomes verifiable by cross-observation.'
          : 'No HTTP encoding produced a socket echo; the fallback remains unverifiable.',
        { attempts, wrote: ids.map((id) => players.name(id)) },
        winner ? 'positive' : 'negative',
      );
    },
  },

  {
    id: 'E2-heartbeat-required',
    oq: 'new',
    title: 'Is the PING heartbeat load-bearing?',
    question: 'Does the server drop a silent client, and after how long?',
    risk: 'safe',
    requires: { offTurn: true, mockOnly: true, minPicks: 6 },
    gates: 'Whether heartbeat failure is a liveness bug that silently loses the draft.',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const gen = ctx.client.generation;
      ctx.client._stopHeartbeat();
      const quietFor = 75000;
      const startedAt = Date.now();
      const dropped = await ctx.waitFor(
        () => !ctx.client.connected || ctx.client.generation !== gen,
        quietFor,
      );
      const survivedMs = Date.now() - startedAt;
      if (ctx.client.connected) ctx.client._startHeartbeat();

      const stillLive = await ctx.live();
      return ctx.answered(
        dropped
          ? `The server dropped a silent client after roughly ${Math.round(survivedMs / 1000)}s.`
          : `The connection survived ${Math.round(quietFor / 1000)}s without a PING` +
            `${stillLive.live ? ' and remained live' : ' but could not be proved live afterwards'}.`,
        { quietWindowMs: quietFor, droppedWithinWindow: dropped, survivedMs, liveAfter: stillLive },
      );
    },
  },

  {
    id: 'E3-eviction-shape',
    oq: 'new',
    title: 'What exactly happens when a second client joins as the same team?',
    question:
      'Which connection survives, what frame does the loser get, and does the ' +
      'winner inherit the queue?',
    risk: 'safe',
    requires: { offTurn: true, mockOnly: true, minPicks: 4, after: ['A1-queue-echo'] },
    gates: 'The supervision story. The owner cannot watch in ESPN\'s room while the agent holds the socket (§6.6).',
    async run(ctx) {
      if (!(await ctx.live()).live) return ctx.inconclusive('socket not proved live');
      const seed = deepPicks(ctx.state, 2, { from: 300, to: 450 });
      if (seed.length < 2) return ctx.inconclusive('not enough deep undrafted players');
      ctx.client.send(`DRAFT_LIST ${seed.map((p) => p.id).join(' ')}`);
      await ctx.client.expect((f) => f.verb === 'DRAFT_LIST', 6000);
      await sleep(500);

      const evictionFrames = ctx.client.collect((f) => ['LEFT'].includes(f.verb), 15000);
      const second = await ctx.openSecondClient();
      if (!second) return ctx.inconclusive('could not open a second connection');

      const secondSuggest = await second.expect((f) => f.verb === 'AUTOSUGGEST', 10000);
      const left = await evictionFrames;
      const primaryStillConnected = ctx.client.connected && !ctx.client.evicted;
      second.close();

      return ctx.answered(
        left.length
          ? `A second connection evicts the first: ${left[0].raw}. The newcomer ` +
            `${secondSuggest && Number(secondSuggest.args[0]) === seed[0].id ? 'inherits the queue' : 'does not obviously inherit the queue'}.`
          : 'No LEFT frame was delivered to the original connection.',
        {
          leftFrames: left.map((f) => f.raw),
          primaryStillConnected,
          primaryEvictedFlag: ctx.client.evicted,
          secondClientAutosuggest: secondSuggest ? players.name(secondSuggest.args[0]) : null,
          queueHead: players.name(seed[0].id),
        },
      );
    },
  },
];

module.exports = { EXPERIMENTS, deepPicks, sleep };
