// The agent's scheduled jobs and the reconciliation wake, kept in the Gateway's
// own scheduler. Every job is a command the scheduler runs when it comes due,
// which sends the job into the owner's conversation the way an event arrives.

const INJECT = "fantasy-events-inject";

// Marks a job as one the tool made. The wake's key is what the scheduler
// converges it by, keeping its anchor across restarts.
const JOB_KEY = "agm.job:";
const WAKE_KEY = "agm.wake";

const WAKE_MESSAGE =
  "This is a reconciliation wake. Read the `scheduled_jobs` skill first, with the `read` tool, and work through it. Create, retime, or retire nothing before you have read it: a job derived from memory is worse than no job at all. If the read itself fails, say so rather than ending the wake quietly.";

function command(argv) {
  // An injector that fails exits non-zero, and a one-shot that fails is
  // disabled rather than retried, so the owner hears of it or nobody does.
  // Delivery stays none because the turn the command starts does the talking.
  const owner = process.env.AGM_OWNER_TELEGRAM_ID;
  return {
    enabled: true,
    sessionTarget: "isolated",
    wakeMode: "now",
    payload: { kind: "command", argv },
    delivery: { mode: "none" },
    ...(owner ? { failureAlert: { channel: "telegram", to: owner, after: 1 } } : {}),
  };
}

export async function convergeWake(cron, everyHours) {
  await cron.add({
    declarationKey: WAKE_KEY,
    name: "Reconciliation wake",
    description: "Asks the agent to reconcile its scheduled jobs against the league.",
    schedule: { kind: "every", everyMs: everyHours * 60 * 60 * 1000 },
    // Waits for a turn already running rather than joining it: nothing in
    // reconciliation is urgent enough to interrupt the owner's conversation.
    ...command([INJECT, "--wait", WAKE_MESSAGE]),
  });
  // Converging never re-enables a job, and the scheduler disables a recurring
  // one after ten failures in a row, so a repaired wake would otherwise stay off.
  const wake = (await cron.list({ includeDisabled: true })).find((job) => job.declarationKey === WAKE_KEY);
  if (wake?.enabled === false) await cron.update(wake.id, { enabled: true });
}

function reply(result) {
  return { content: [{ type: "text", text: JSON.stringify(result) }], details: result };
}

async function owned(cron) {
  return (await cron.list({ includeDisabled: true })).filter((job) => job.declarationKey?.startsWith(JOB_KEY));
}

// A job the release's own scheduler tool made runs detached under the tool list
// it was made with, and since that tool is denied nothing can list or retire
// it. One still ahead is carried over under its name, and the rest removed.
export async function adoptNativeJobs(cron) {
  const native = (await cron.list({ includeDisabled: true })).filter(
    (job) => job.scheduledToolPolicy?.mode === "account",
  );
  for (const job of native) {
    const at = job.schedule?.kind === "at" ? job.schedule.at : undefined;
    if (job.enabled !== false && at && Date.parse(at) > Date.now() && job.payload?.message) {
      await schedule(cron, { name: job.name, at, instruction: job.payload.message });
    }
    await cron.remove(job.id);
  }
}

async function schedule(cron, { name, at, instruction }) {
  if (!name || !at || !instruction) throw new Error("schedule needs a name, an at, and an instruction");
  const due = Date.parse(at);
  if (Number.isNaN(due)) throw new Error(`at is not an instant: ${at}`);
  // The scheduler runs a past instant at once, so an anchor already passed would
  // fire again every time a wake schedules it.
  if (due <= Date.now()) throw new Error(`at is already past: ${at}`);
  // Replaced outright rather than converged by its key, which would keep a
  // failed job disabled and list the instruction it was first given.
  const existing = (await owned(cron)).find((job) => job.name === name);
  if (existing) await cron.remove(existing.id);
  await cron.add({
    declarationKey: `${JOB_KEY}${name}`,
    name,
    description: instruction,
    schedule: { kind: "at", at },
    deleteAfterRun: true,
    ...command([INJECT, `Scheduled job ${name}, due ${at}: ${instruction}`]),
  });
  return { scheduled: name, at };
}

async function list(cron) {
  return {
    jobs: (await owned(cron)).map((job) => ({
      name: job.name,
      at: job.schedule?.at,
      instruction: job.description,
      // A one-shot left disabled is one whose delivery failed.
      ...(job.enabled === false ? { failed: job.state?.lastError ?? true } : {}),
    })),
  };
}

async function cancel(cron, { name }) {
  if (!name) throw new Error("cancel needs a name");
  const job = (await owned(cron)).find((each) => each.name === name);
  if (!job) throw new Error(`no job named ${name}`);
  await cron.remove(job.id);
  return { cancelled: name };
}

export const TOOL = "jobs";

export function jobsTool(scheduler) {
  return {
    name: TOOL,
    description:
      "Schedule, list, or cancel a job that brings an instruction back to this conversation at a set instant. A job's name is its identity: scheduling a name that already exists moves that job to the new instant and instruction rather than adding a second one. A job that comes due while a turn is running joins that turn.",
    parameters: {
      type: "object",
      additionalProperties: false,
      properties: {
        action: { type: "string", enum: ["schedule", "list", "cancel"] },
        name: { type: "string", description: "The job's identity, for schedule and cancel." },
        at: {
          type: "string",
          description: "For schedule: the instant it comes due, as ISO 8601 with an offset. Not in the past.",
        },
        instruction: { type: "string", description: "For schedule: what the turn it starts should do." },
      },
      required: ["action"],
    },
    async execute(_id, params) {
      const cron = scheduler();
      if (!cron) throw new Error("the scheduler is not running");
      if (params.action === "schedule") return reply(await schedule(cron, params));
      if (params.action === "list") return reply(await list(cron));
      if (params.action === "cancel") return reply(await cancel(cron, params));
      throw new Error(`unknown action: ${params.action}`);
    },
  };
}
