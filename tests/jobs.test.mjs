// Every job the agent schedules is timed through this tool, so an error here
// moves every job at once and nothing reports it.
import assert from "node:assert/strict";
import test from "node:test";

import { jobsTool } from "../openclaw/plugin/jobs.mjs";

function scheduler() {
  const jobs = [];
  return { jobs, cron: { list: async () => jobs, add: async (job) => jobs.push(job), remove: async () => {} } };
}

async function schedule(params) {
  const { jobs, cron } = scheduler();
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
