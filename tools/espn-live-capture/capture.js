'use strict';
/**
 * ESPN Fantasy live-page network recorder.
 *
 * Drives a persistent Chromium profile through the DevTools protocol and
 * records every request, response body, WebSocket frame, and EventSource
 * message, plus the JS initiator stack for each call.
 */

const fs = require('fs');
const path = require('path');
/** Playwright is installed for the draft harness; share that install. */
const fromHarness = (name) =>
  require(require.resolve(name, { paths: [path.join(__dirname, '..', 'espn-draft-harness')] }));
const { chromium } = fromHarness('playwright');

function parseArgs(argv) {
  const out = { urls: [], dwell: 30000, profile: null, outDir: null, login: false, headless: false };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--login') out.login = true;
    else if (a === '--headless') out.headless = true;
    else if (a === '--url') out.urls.push(argv[++i]);
    else if (a === '--dwell') out.dwell = parseInt(argv[++i], 10);
    else if (a === '--profile') out.profile = argv[++i];
    else if (a === '--out') out.outDir = argv[++i];
    else throw new Error(`unknown arg ${a}`);
  }
  return out;
}

const args = parseArgs(process.argv);
if (!args.profile) throw new Error('--profile is required');

function ts() {
  return new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z');
}

/** Label a page URL well enough to name its capture directory. */
function slug(u) {
  try {
    const p = new URL(u);
    return (p.pathname.replace(/^\/+|\/+$/g, '').replace(/\//g, '-') || 'root').slice(0, 60);
  } catch {
    return 'page';
  }
}

/**
 * site.api.espn.com refuses a request that declares automation, and headless
 * Chromium says so in both the sec-ch-ua client hint and the User-Agent. The
 * channel settles the hint; derivedUserAgent settles the string.
 */
const CHROMIUM = { channel: 'chromium' };

/** Chromium's own User-Agent with the automation marker removed. */
async function derivedUserAgent() {
  const browser = await chromium.launch({ headless: true, ...CHROMIUM });
  try {
    const page = await browser.newPage();
    const ua = await page.evaluate(() => navigator.userAgent);
    return ua.replace('HeadlessChrome', 'Chrome');
  } finally {
    await browser.close();
  }
}

async function login() {
  fs.mkdirSync(args.profile, { recursive: true });
  const ctx = await chromium.launchPersistentContext(args.profile, {
    headless: false,
    ...CHROMIUM,
    viewport: { width: 1440, height: 900 },
    args: ['--disable-blink-features=AutomationControlled'],
  });
  const page = ctx.pages()[0] || (await ctx.newPage());
  await page.goto('https://www.espn.com/fantasy/', { waitUntil: 'domcontentloaded' }).catch(() => {});
  process.stderr.write('Waiting for ESPN login (SWID + espn_s2 cookies). Sign in in the open window.\n');
  const deadline = Date.now() + 15 * 60 * 1000;
  while (Date.now() < deadline) {
    const jar = await ctx.cookies(['https://fantasy.espn.com', 'https://www.espn.com']);
    const names = new Set(jar.map((c) => c.name));
    if (names.has('SWID') && names.has('espn_s2')) {
      process.stderr.write('Both cookies present. Session saved to the profile.\n');
      // Give Chromium time to flush the cookie jar into the profile directory.
      await new Promise((r) => setTimeout(r, 3000));
      await ctx.close();
      return;
    }
    await new Promise((r) => setTimeout(r, 2000));
  }
  await ctx.close();
  throw new Error('timed out waiting for login');
}

/**
 * Attach CDP recorders to one page and stream everything it does into outDir.
 */
async function recordPage(ctx, url, outDir) {
  fs.mkdirSync(path.join(outDir, 'bodies'), { recursive: true });
  const indexFd = fs.openSync(path.join(outDir, 'index.jsonl'), 'a');
  const wsFd = fs.openSync(path.join(outDir, 'ws.jsonl'), 'a');
  // recordPage runs once per target and closed descriptor numbers get reused, so
  // a late event from a finished page would otherwise write into the next one.
  let closed = false;
  const write = (fd, obj) => {
    if (closed) return;
    fs.writeSync(fd, JSON.stringify(obj) + '\n');
  };

  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable', {
    // Bodies are read back out of these buffers on loadingFinished; an evicted
    // body cannot be fetched again.
    maxResourceBufferSize: 256 * 1024 * 1024,
    maxTotalBufferSize: 512 * 1024 * 1024,
  });
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');

  const reqs = new Map();
  const inFlight = new Set();
  let bodyCount = 0;

  cdp.on('Network.requestWillBeSent', (e) => {
    reqs.set(e.requestId, {
      requestId: e.requestId,
      url: e.request.url,
      method: e.request.method,
      requestHeaders: e.request.headers,
      postData: e.request.postData ? e.request.postData.slice(0, 20000) : undefined,
      type: e.type,
      initiator: e.initiator,
      wallTime: e.wallTime,
      ts: e.timestamp,
    });
  });

  cdp.on('Network.responseReceived', (e) => {
    const r = reqs.get(e.requestId);
    if (!r) return;
    r.status = e.response.status;
    r.responseHeaders = e.response.headers;
    r.mimeType = e.response.mimeType;
    r.remoteIP = e.response.remoteIPAddress;
    r.fromCache = e.response.fromDiskCache || e.response.fromPrefetchCache;
    r.protocol = e.response.protocol;
  });

  cdp.on('Network.loadingFinished', (e) => {
    const r = reqs.get(e.requestId);
    if (!r) return;
    r.encodedDataLength = e.encodedDataLength;
    // A CORS preflight has no body, and asking for one returns "No resource with
    // given identifier", which reads in the capture as a lost response.
    if (r.method === 'OPTIONS') {
      write(indexFd, r);
      reqs.delete(e.requestId);
      return;
    }
    // Tracked so the drain below can wait for it; the body is only fetchable
    // while the browser still holds it, so this cannot be deferred.
    const pending = (async () => {
    try {
      const { body, base64Encoded } = await cdp.send('Network.getResponseBody', { requestId: e.requestId });
      if (body && body.length) {
        const name = `${String(++bodyCount).padStart(4, '0')}.txt`;
        fs.writeFileSync(path.join(outDir, 'bodies', name), base64Encoded ? Buffer.from(body, 'base64') : body);
        r.bodyFile = name;
        r.bodyLength = body.length;
      }
    } catch (err) {
      r.bodyError = String(err.message || err).slice(0, 200);
    }
    write(indexFd, r);
    reqs.delete(e.requestId);
    })().catch(() => {});
    inFlight.add(pending);
    void pending.finally(() => inFlight.delete(pending));
  });

  cdp.on('Network.loadingFailed', (e) => {
    const r = reqs.get(e.requestId);
    if (!r) return;
    r.failed = e.errorText;
    r.canceled = e.canceled;
    write(indexFd, r);
    reqs.delete(e.requestId);
  });

  cdp.on('Network.webSocketCreated', (e) =>
    write(wsFd, { kind: 'ws-created', requestId: e.requestId, url: e.url, initiator: e.initiator }),
  );
  cdp.on('Network.webSocketWillSendHandshakeRequest', (e) =>
    write(wsFd, { kind: 'ws-handshake-request', requestId: e.requestId, headers: e.request.headers }),
  );
  cdp.on('Network.webSocketHandshakeResponseReceived', (e) =>
    write(wsFd, { kind: 'ws-handshake-response', requestId: e.requestId, status: e.response.status, headers: e.response.headers }),
  );
  cdp.on('Network.webSocketFrameSent', (e) =>
    write(wsFd, { kind: 'ws-sent', requestId: e.requestId, t: e.timestamp, payload: String(e.response.payloadData).slice(0, 20000) }),
  );
  cdp.on('Network.webSocketFrameReceived', (e) =>
    write(wsFd, { kind: 'ws-recv', requestId: e.requestId, t: e.timestamp, payload: String(e.response.payloadData).slice(0, 20000) }),
  );
  cdp.on('Network.webSocketFrameError', (e) => write(wsFd, { kind: 'ws-error', requestId: e.requestId, error: e.errorMessage }));
  cdp.on('Network.webSocketClosed', (e) => write(wsFd, { kind: 'ws-closed', requestId: e.requestId, t: e.timestamp }));
  cdp.on('Network.eventSourceMessageReceived', (e) =>
    write(wsFd, { kind: 'sse', requestId: e.requestId, t: e.timestamp, eventName: e.eventName, eventId: e.eventId, data: String(e.data).slice(0, 20000) }),
  );

  const consoleFd = fs.openSync(path.join(outDir, 'console.jsonl'), 'a');
  page.on('console', (m) => {
    try {
      write(consoleFd, { type: m.type(), text: m.text().slice(0, 4000) });
    } catch {}
  });
  page.on('pageerror', (err) => write(consoleFd, { type: 'pageerror', text: String(err).slice(0, 4000) }));

  process.stderr.write(`navigating ${url}\n`);
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 90000 });
  } catch (err) {
    write(consoleFd, { type: 'nav-error', text: String(err.message || err).slice(0, 1000) });
  }

  // Dwell so polling loops, live updates, and lazy panels have time to fire.
  await new Promise((r) => setTimeout(r, args.dwell));

  // Registrations a network log cannot show: service workers, push subscription,
  // storage keys.
  let env = null;
  try {
    env = await page.evaluate(async () => {
      const regs = 'serviceWorker' in navigator ? await navigator.serviceWorker.getRegistrations() : [];
      const out = {
        finalUrl: location.href,
        title: document.title,
        notificationPermission: typeof Notification !== 'undefined' ? Notification.permission : null,
        serviceWorkers: regs.map((r) => ({ scope: r.scope, script: r.active && r.active.scriptURL })),
        pushSubscribed: null,
      };
      try {
        if (regs[0] && regs[0].pushManager) {
          const sub = await regs[0].pushManager.getSubscription();
          out.pushSubscribed = sub ? sub.endpoint : false;
        }
      } catch (e) {
        out.pushError = String(e);
      }
      return out;
    });
  } catch (err) {
    env = { evalError: String(err.message || err) };
  }
  fs.writeFileSync(path.join(outDir, 'page-env.json'), JSON.stringify(env, null, 2));

  // A body is read back over this page's CDP session, so closing the page first
  // detaches the session and fails every fetch still running.
  await cdp.send('Page.stopLoading').catch(() => {});
  const drainBy = Date.now() + 10000;
  while (inFlight.size > 0 && Date.now() < drainBy) {
    await Promise.race([
      Promise.allSettled([...inFlight]),
      new Promise((r) => setTimeout(r, 200)),
    ]);
  }

  await page.close().catch(() => {});
  await cdp.detach().catch(() => {});

  for (const r of reqs.values()) write(indexFd, { ...r, unfinished: true });
  closed = true;

  fs.closeSync(indexFd);
  fs.closeSync(wsFd);
  fs.closeSync(consoleFd);
}

async function main() {
  if (args.login) return login();
  if (!args.outDir) throw new Error('--out is required for capture mode');
  fs.mkdirSync(args.outDir, { recursive: true });

  // Applied in both modes: --headless decides whether a window appears, and a
  // capture must not depend on that for what the far end sees.
  const ctx = await chromium.launchPersistentContext(args.profile, {
    headless: args.headless,
    ...CHROMIUM,
    userAgent: await derivedUserAgent(),
    viewport: { width: 1440, height: 900 },
    args: ['--disable-blink-features=AutomationControlled'],
  });

  for (const page of ctx.pages()) await page.close().catch(() => {});

  for (const url of args.urls) {
    const dir = path.join(args.outDir, `${slug(url)}-${ts()}`);
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'target.json'), JSON.stringify({ url, dwellMs: args.dwell }, null, 2));
    await recordPage(ctx, url, dir);
    process.stderr.write(`done ${url}\n`);
  }
  await ctx.close();
}

main().catch((err) => {
  process.stderr.write(String(err.stack || err) + '\n');
  process.exit(1);
});
