'use strict';
/**
 * Subscribe to one ESPN FastCast topic and print what it pushes.
 *
 * No browser and no credentials: the traffic manager hands a host and a token
 * to anyone who asks.
 */

const path = require('path');
/** ws is installed for the draft harness; share that install. */
const fromHarness = (name) =>
  require(require.resolve(name, { paths: [path.join(__dirname, '..', 'espn-draft-harness')] }));
const WebSocket = fromHarness('ws');

const zlib = require('zlib');

const TRAFFIC_MANAGER = 'https://fastcast.semfs.engsvc.go.com/public/websockethost';
// The ESPN web bundle hardcodes this profile id into the socket path.
const BUSINESS_ID = 12000;

const topic = process.argv[2];
const seconds = parseInt(process.argv[3] || '60', 10);
if (!topic) throw new Error('usage: node fastcast.js <topic> [seconds]');

/**
 * A push payload is base64 of a zlib stream whenever the envelope sets `~c`.
 * An uncompressed one can arrive as the JSON itself rather than as its text.
 */
function decode(payload, compressed) {
  if (compressed) return JSON.parse(zlib.inflateSync(Buffer.from(payload, 'base64')).toString());
  return typeof payload === 'string' ? JSON.parse(payload) : payload;
}

function describe(patch) {
  if (!Array.isArray(patch)) return `  ${JSON.stringify(patch).slice(0, 300)}`;
  return patch
    .slice(0, 8)
    .map((op) =>
      // A remove op has no value, and JSON.stringify(undefined) returns undefined, not a string.
      op && op.op
        ? `  ${op.op} ${String(op.path).slice(0, 96)} = ${String(JSON.stringify(op.value)).slice(0, 56)}`
        : `  ${JSON.stringify(op).slice(0, 140)}`,
    )
    .join('\n');
}

async function main() {
  const tm = await (await fetch(TRAFFIC_MANAGER)).json();
  const url = `wss://${tm.ip}:${tm.securePort}/FastcastService/pubsub/profiles/${BUSINESS_ID}?TrafficManager-Token=${tm.token}`;
  const ws = new WebSocket(url, { origin: 'https://fantasy.espn.com' });

  const startedAt = Date.now();
  const at = () => `${((Date.now() - startedAt) / 1000).toFixed(1)}s`;
  let pushes = 0;

  ws.on('open', () => ws.send(JSON.stringify({ op: 'C' })));
  // Without these a dropped socket is indistinguishable from a quiet topic.
  ws.on('error', (err) => console.log(at(), 'ERROR', err && err.message));
  ws.on('close', (code) => console.log(at(), `CLOSED code=${code}`));

  ws.on('message', (raw) => {
    let frame;
    try {
      frame = JSON.parse(raw.toString());
    } catch {
      return;
    }
    if (frame.op === 'C' && frame.sid) {
      console.log(at(), `connected rc=${frame.rc}`);
      ws.send(JSON.stringify({ op: 'S', sid: frame.sid, tc: topic }));
      return;
    }
    if (frame.op === 'S') {
      console.log(at(), `SUBSCRIBE rc=${frame.rc} tc=${frame.tc}`);
      return;
    }
    // The checkpoint is a URL, and it is the snapshot every later patch edits.
    if (frame.op === 'H') {
      console.log(at(), 'checkpoint:', String(frame.pl || '(none)'));
      return;
    }
    if (frame.op !== 'P') return;

    let envelope;
    try {
      envelope = JSON.parse(frame.pl);
    } catch {
      return;
    }
    if (!envelope || !envelope.pl) return;
    pushes++;
    let body;
    try {
      body = decode(envelope.pl, envelope['~c'] === 1);
    } catch (err) {
      console.log(at(), `PUSH #${pushes} undecodable: ${err.message}`);
      return;
    }
    const keys = Object.keys(body);
    console.log(`\n${at()} PUSH #${pushes}  keys=[${keys.slice(0, 6).join(',')}${keys.length > 6 ? ',…' : ''}]`);
    console.log(describe(Array.isArray(body) ? body : Object.values(body)));
  });

  setTimeout(() => {
    console.log(`\n(${pushes} pushes in ${seconds}s)`);
    process.exit(0);
  }, seconds * 1000);
}

main().catch((err) => {
  process.stderr.write(`${err.stack || err}\n`);
  process.exit(1);
});
