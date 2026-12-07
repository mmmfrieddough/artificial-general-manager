// What the plugin's handlers did, kept for the host's health collector.

import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

// Under the runtime's state directory, where the collector reads the same path.
export const RECORD = join("agm-context", "outcomes.json");

const KEPT_BUILDS = 20;

function read(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8")) ?? {};
  } catch {
    return {};
  }
}

// Replaced whole, so the collector never reads a record half written.
function write(path, record) {
  mkdirSync(dirname(path), { recursive: true });
  const staged = `${path}.${process.pid}`;
  writeFileSync(staged, JSON.stringify(record));
  renameSync(staged, path);
}

// A run the release retries builds the reference again, so a later attempt
// replaces its run's earlier one and the record keeps one build per turn.
// Handlers the plugin no longer registers are dropped, or a count left by one
// renamed while failing would never clear.
export function recordBuild(path, build, handlers) {
  const record = read(path);
  const builds = (record.builds ?? []).filter((kept) => build.run === undefined || kept.run !== build.run);
  const registered = Object.entries(record.handlers ?? {}).filter(([name]) => handlers.has(name));
  write(path, {
    builds: [...builds, build].slice(-KEPT_BUILDS),
    handlers: Object.fromEntries(registered),
  });
}

// Written only when a handler's failures in a row change, so a handler that
// runs on every message write costs a read rather than a write. A retried
// attempt of a run already counted as failed adds nothing, so a count is of
// turns wherever the release says which run a call belongs to.
export function recordRun(path, name, failed, run) {
  const record = read(path);
  const handlers = record.handlers ?? {};
  const before = handlers[name] ?? { failing: 0 };
  if (failed && run !== undefined && before.run === run) return;
  const failing = failed ? before.failing + 1 : 0;
  if (failing === before.failing) return;
  const counted = { failing, at: Date.now() / 1000, ...(failed && { run }) };
  write(path, { ...record, handlers: { ...handlers, [name]: counted } });
}

// The plugin's hooks, each registered through `on` so that every run is
// recorded under a name. The record's path is asked for when a run is recorded,
// so registering the plugin asks nothing of the runtime. A record that cannot be
// written costs the collector its view, never the turn its handler.
export function recordedHooks(api) {
  const handlers = new Set();
  const guarded =
    (write) =>
    (...args) => {
      try {
        write(join(api.runtime.state.resolveStateDir(), RECORD), ...args);
      } catch (error) {
        api.logger.warn(`agm-context: no outcome recorded for the health check: ${error.message}`);
      }
    };
  const run = guarded(recordRun);
  // Logged here as well as counted: the release logs a failing handler for
  // some hooks and not others.
  const failed = (name, error, ctx) => {
    api.logger.warn(`agm-context: the ${name} handler failed: ${error?.message ?? error}`);
    run(name, true, ctx?.runId);
  };
  return {
    build: guarded((path, build) => recordBuild(path, build, handlers)),
    // A handler that returns synchronously still does, since some hooks require
    // it, and a failure still reaches the release.
    on(hook, name, handler, options) {
      handlers.add(name);
      const recorded = (event, ctx) => {
        let result;
        try {
          result = handler(event, ctx);
        } catch (error) {
          failed(name, error, ctx);
          throw error;
        }
        if (!(result instanceof Promise)) {
          run(name, false);
          return result;
        }
        return result.then(
          (value) => {
            run(name, false);
            return value;
          },
          (error) => {
            failed(name, error, ctx);
            throw error;
          },
        );
      };
      api.on(hook, recorded, options);
    },
  };
}
