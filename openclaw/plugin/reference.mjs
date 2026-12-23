// The current fantasy reference for one turn, or a notice standing in for it.

import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

// Two of the recorder's polls, each of which has the service render the
// reference again, so an older file is one that has stopped being replaced.
const LATEST_FOR_MS = 10 * 60_000;

// Where the installation's Python processes keep their state.
function stateDir() {
  return process.env.AGM_STATE_DIR || join(homedir(), ".local", "state", "agm");
}

function writtenAt(path) {
  return statSync(path, { throwIfNoEntry: false })?.mtimeMs ?? 0;
}

export function latestRendering(directory = stateDir()) {
  const path = join(directory, "reference.txt");
  const at = statSync(path).mtimeMs;
  const age = Date.now() - at;
  if (age > LATEST_FOR_MS) throw new Error(`the latest is ${Math.round(age / 60_000)} minutes old`);
  // The message that installs a login starts its turn at once, before the
  // service has rendered what the login opened.
  if (["espn-profile.json", "espn-credentials.json"].some((name) => writtenAt(join(directory, name)) > at)) {
    throw new Error("the latest is from before the league or login now installed");
  }
  return readFileSync(path, "utf8");
}

// The ready rendering for a turn someone is waiting on. A turn the system starts
// has nobody waiting, and an event's has to show the league with the event in
// it, which the ready one may still be a moment behind.
export function latestFor(ctx) {
  return ctx.inputProvenance?.kind === "internal_system" ? undefined : () => latestRendering();
}

// How long the release waits for the handler. Past it, the release drops the
// handler's whole result and the turn carries nothing in its place. The
// length is headroom for a slow host rather than a target.
export const REFERENCE_BUDGET_MS = 30_000;

// Time left to report a render that was stopped, before the release stops
// waiting.
const NOTICE_MARGIN_MS = 1_000;

export function unavailable(reason) {
  return (
    `No current fantasy reference this turn: assembling it ${reason}. ` +
    "Read the league state this turn needs with the tools rather than from memory or earlier turns."
  );
}

// The release says whether it still waits for this handler. Once it has
// stopped, it has run the turn without the reference.
function awaited(invocation) {
  try {
    invocation?.assertActive();
    return true;
  } catch {
    return false;
  }
}

// `latest()` returns the rendering that is ready, and throws where there is none
// to use. Then, or without a `latest`, the turn waits for `render`.
//
// `render(timeoutMs)` resolves to the renderer's output, and rejects once it
// fails or runs past `timeoutMs`, setting `killed` in the latter case as
// `execFile` does. `record` is given the outcome, `built` for a ready rendering
// too, and how long the turn waited, and `invocation` is the release's handle on
// this run of the handler.
export async function referenceContext(latest, render, logger, record, invocation) {
  const limit = REFERENCE_BUDGET_MS - NOTICE_MARGIN_MS;
  const started = performance.now();
  const built = (outcome) =>
    record({
      at: Date.now() / 1000,
      seconds: Math.round(performance.now() - started) / 1000,
      limit: limit / 1000,
      outcome,
    });
  if (latest) {
    try {
      const ready = latest();
      built("built");
      return ready;
    } catch (error) {
      logger.warn(`agm-context: rendering the fantasy reference in the turn: ${error.message}`);
    }
  }
  try {
    const { stdout } = await render(limit);
    built(awaited(invocation) ? "built" : "timed out");
    return stdout;
  } catch (error) {
    const reason = error.killed ? "timed out" : "failed";
    built(reason);
    logger.warn(`agm-context: no current fantasy reference this turn, ${reason}: ${error.message}`);
    return unavailable(reason);
  }
}
