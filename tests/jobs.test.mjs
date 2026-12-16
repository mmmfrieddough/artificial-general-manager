// Every job the agent schedules is timed through this tool, so an error here
// moves every job at once and nothing reports it.
import assert from "node:assert/strict";
import test from "node:test";

import { convergeWake, jobsTool } from "../openclaw/plugin/jobs.mjs";

async function schedule(params) {
  const jobs = [];
  const cron = { list: async () => jobs, add: async (job) => jobs.push(job), remove: async () => {} };
  const result = await jobsTool(() => cron).execute("call", { action: "schedule", name: "job", instruction: "do it", ...params });
  return { due: result.details.due, stored: jobs[0].schedule.at };
}

test("the due time is the anchor moved by the offset, in UTC", async () => {
  const { due, stored } = await schedule({ at: "2099-09-30T03:00:00-04:00", offsetMinutes: -30 });
  assert.equal(due, "2099-09-30T06:30:00.000Z");
  assert.equal(stored, due);
});

test("an anchor without a zone is refused rather than read in the host's", async () => {
  await assert.rejects(schedule({ at: "2099-09-30T07:00:00" }), /with an offset/);
});

test("a due time already behind is refused, whatever the anchor", async () => {
  await assert.rejects(schedule({ at: "2099-09-30T07:00:00Z", offsetMinutes: -60 * 24 * 365 * 100 }), /already past/);
});


test("the wake is converged once the scheduler stops refusing writes", async () => {
  const added = [];
  let refusals = 2;
  const cron = {
    add: async (job) => {
      if (refusals-- > 0) throw new Error("Agent main has not completed startup inspection and preparation.");
      added.push(job);
    },
    list: async () => added,
  };
  await convergeWake(cron, 6, { delayMs: 0 });
  assert.equal(added.length, 1);
  assert.equal(added[0].declarationKey, "agm.wake");
});

test("a scheduler that keeps refusing fails the wake once the attempts run out", async () => {
  const cron = { add: async () => { throw new Error("refused"); }, list: async () => [] };
  await assert.rejects(convergeWake(cron, 6, { attempts: 3, delayMs: 0 }), /refused/);
});
