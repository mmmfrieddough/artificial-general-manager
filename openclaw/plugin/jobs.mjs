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
    wakeMode: "now",
    payload: { kind: "command", argv },
    delivery: { mode: "none" },
    ...(owner ? { failureAlert: { channel: "telegram", to: owner, after: 1 } } : {}),
  };
}

// The first start after the release migrates its databases reconciles the
// scheduler before the agent is admitted, and the scheduler refuses writes until
// it is. Reconciliation is signalled once per start, so the wake is retried
// rather than left as it was until the next one.
export async function convergeWake(cron, everyHours, { attempts = 30, delayMs = 10_000 } = {}) {
  const wake = {
    declarationKey: WAKE_KEY,
    name: "Reconciliation wake",
    description: "Asks the agent to reconcile its scheduled jobs against the league.",
    schedule: { kind: "every", everyMs: everyHours * 60 * 60 * 1000 },
    ...command([INJECT, WAKE_MESSAGE]),
  };
  for (let attempt = 1; ; attempt += 1) {
    try {
      await cron.add(wake);
      break;
    } catch (error) {
      if (attempt >= attempts) throw error;
      await new Promise((resolve) => setTimeout(resolve, delayMs));
    }
  }
  // Converging never re-enables a job, and the scheduler disables a recurring
  // one after ten failures in a row, so a repaired wake would otherwise stay off.
  const stored = (await cron.list({ includeDisabled: true })).find((job) => job.declarationKey === WAKE_KEY);
  if (stored?.enabled === false) await cron.update(stored.id, { enabled: true });
}

function reply(result) {
  return { content: [{ type: "text", text: JSON.stringify(result) }], details: result };
}

async function owned(cron) {
  return (await cron.list({ includeDisabled: true })).filter((job) => job.declarationKey?.startsWith(JOB_KEY));
}

// A timestamp with no offset is read in the host's zone, which is not the
// zone of whatever the anchor was read from.
export const OFFSET = /(Z|[+-]\d{2}:\d{2})$/;

async function schedule(cron, { name, at, offsetMinutes = 0, cron: expr, tz, instruction }) {
  if (!name || !instruction) throw new Error("schedule needs a name and an instruction");
  if (Boolean(at) === Boolean(expr)) throw new Error("schedule needs either an at or a cron, not both");
  if (offsetMinutes && !at) throw new Error("offsetMinutes applies to an at, not a cron");
  let when;
  if (at) {
    const anchor = OFFSET.test(at) ? Date.parse(at) : NaN;
    if (Number.isNaN(anchor)) throw new Error(`at is not an instant with an offset: ${at}`);
    if (!Number.isInteger(offsetMinutes)) throw new Error(`offsetMinutes is not a whole number: ${offsetMinutes}`);
    const dueMs = anchor + offsetMinutes * 60 * 1000;
    const due = new Date(dueMs).toISOString();
    // The scheduler runs a past instant at once, so a due time already passed
    // would fire again every time a wake schedules it.
    if (dueMs <= Date.now()) throw new Error(`the job would be due at ${due}, which is already past`);
    when = { schedule: { kind: "at", at: due }, deleteAfterRun: true, text: `due ${due}` };
  } else {
    // Without a zone the expression is read in the host's, which is not the owner's.
    if (!tz) throw new Error("a cron needs a tz");
    when = { schedule: { kind: "cron", expr, tz }, text: `recurring ${expr} (${tz})` };
  }
  // Replaced outright rather than converged by its key, which would keep a
  // failed job disabled and list the instruction it was first given.
  const existing = (await owned(cron)).find((job) => job.name === name);
  if (existing) await cron.remove(existing.id);
  await cron.add({
    declarationKey: `${JOB_KEY}${name}`,
    name,
    description: instruction,
    schedule: when.schedule,
    ...(when.deleteAfterRun ? { deleteAfterRun: true } : {}),
    ...command([INJECT, `Scheduled job ${name}, ${when.text}: ${instruction}`]),
  });
  return { scheduled: name, ...(at ? { due: when.schedule.at, anchor: at, offsetMinutes } : { cron: expr, tz }) };
}

async function list(cron) {
  return {
    jobs: (await owned(cron)).map((job) => ({
      name: job.name,
      ...(job.schedule?.kind === "cron"
        ? { cron: job.schedule.expr, tz: job.schedule.tz }
        : { at: job.schedule?.at }),
      instruction: job.description,
      // A job left disabled is one whose delivery kept failing.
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
      "Schedule, list, or cancel a job that brings an instruction back to this conversation, once at an instant or on a recurring schedule. A job's name is its identity: scheduling a name that already exists replaces that job rather than adding a second one. A job that comes due while a turn is running joins that turn.",
    parameters: {
      type: "object",
      additionalProperties: false,
      properties: {
        action: { type: "string", enum: ["schedule", "list", "cancel"] },
        name: { type: "string", description: "The job's identity, for schedule and cancel." },
        at: {
          type: "string",
          description: "For a one-off job: the instant it is timed from, as ISO 8601 with an offset, such as 2026-09-30T07:00:00Z. Pass the instant the league or schedule reported, unchanged.",
        },
        offsetMinutes: {
          type: "integer",
          description: "With at: minutes from that instant to when the job comes due, negative for before it. Defaults to 0. The result must not be in the past, and comes back as due.",
        },
        cron: {
          type: "string",
          description: "For a recurring job, instead of at: a five-field cron expression, such as 0 9 * * 2 for Tuesdays at 9:00.",
        },
        tz: { type: "string", description: "With cron: the IANA time zone it is read in." },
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
