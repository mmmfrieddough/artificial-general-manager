// The current fantasy reference for one turn, or a notice standing in for it.

// How long the release waits for the handler. Past it, the release drops the
// handler's whole result and the turn carries nothing in its place. The
// renderer bounds its own reads, so this is headroom for a slow host rather
// than a target.
export const REFERENCE_BUDGET_MS = 30_000;

// Time left to report a render that was stopped, before the release stops
// waiting. A render stopped this way is not left calling ESPN.
const NOTICE_MARGIN_MS = 1_000;

export function unavailable(reason) {
  return (
    `No current fantasy reference this turn: assembling it ${reason}. ` +
    "Read the league state this turn needs with the tools rather than from memory or earlier turns."
  );
}

// `render(timeoutMs)` resolves to the renderer's output, and rejects once it
// fails or runs past `timeoutMs`, setting `killed` in the latter case as
// `execFile` does.
export async function referenceContext(render, logger) {
  try {
    return (await render(REFERENCE_BUDGET_MS - NOTICE_MARGIN_MS)).stdout;
  } catch (error) {
    const reason = error.killed ? "timed out" : "failed";
    logger.warn(`agm-context: no current fantasy reference this turn, ${reason}: ${error.message}`);
    return unavailable(reason);
  }
}
