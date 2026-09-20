'use strict';
/**
 * Turn one capture directory into an endpoint inventory.
 *
 * Separates ESPN application traffic from advertising and analytics, collapses
 * ids out of paths so repeats group, and measures the interval between repeats
 * of the same URL so polling loops show up as cadence rather than as volume.
 */

const fs = require('fs');
const path = require('path');

// Only trackers ESPN and Disney front under their own names reach this: the
// host allowlist below has already dropped every third-party ad domain.
const NOISE = /demdex|omtrdc|adobedtm|chartbeat|comscore|scorecardresearch/;

const STATIC = /\.(png|jpe?g|gif|svg|webp|woff2?|ttf|eot|ico|mp4|m3u8|ts|css|js)(\?|$)/i;
// Pure asset delivery: image combiner, font/script CDNs. No API surface here.
const ASSET_HOST = /^(a|secure)\.espncdn\.com$|^cdn1?\.espn\.net$|^cdn\.espn\.com$/;
const ASSET_PATH = /^\/combiner\/|^\/redesign\/|^\/prod\/assets\//;

/** Collapse numeric and uuid path segments so repeated calls group together. */
function template(pathname) {
  return pathname
    .split('/')
    .map((seg) => {
      if (/^\d{3,}$/.test(seg)) return '{id}';
      if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(seg)) return '{uuid}';
      // URL.pathname keeps the braces percent-encoded, which is the only form a
      // SWID arrives in here.
      if (/^%7B[0-9A-F-]+%7D$/i.test(seg)) return '{SWID}';
      return seg;
    })
    .join('/');
}

function loadDir(dir) {
  const idx = path.join(dir, 'index.jsonl');
  if (!fs.existsSync(idx)) return [];
  return fs
    .readFileSync(idx, 'utf8')
    .trim()
    .split('\n')
    .filter(Boolean)
    .map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    })
    .filter(Boolean)
    .map((r) => {
      r._dir = dir;
      return r;
    });
}

function main() {
  const [dir, ...extra] = process.argv.slice(2);
  if (!dir || extra.length) {
    // Merging directories would average across page loads, which is not a cadence.
    throw new Error('usage: node analyze.js <one capture directory>');
  }
  const rows = loadDir(dir);

  const endpoints = new Map();
  for (const r of rows) {
    let u;
    try {
      u = new URL(r.url);
    } catch {
      continue;
    }
    if (!/espn|disney|go\.com/i.test(u.host)) continue;
    if (NOISE.test(u.host)) continue;
    if (STATIC.test(u.pathname)) continue;
    if (ASSET_HOST.test(u.host) || ASSET_PATH.test(u.pathname)) continue;

    const pathTemplate = template(u.pathname);
    const key = `${r.method} ${u.host}${pathTemplate}`;
    if (!endpoints.has(key)) {
      endpoints.set(key, {
        key, host: u.host, method: r.method, pathTemplate,
        count: 0, statuses: new Set(), params: new Set(), samples: [], times: [],
        pollingIntervalHeader: new Set(), cacheControl: new Set(), contentType: new Set(),
        initiators: new Set(), bodies: [], reqHeaders: new Set(), postDatas: [],
      });
    }
    const e = endpoints.get(key);
    e.count++;
    if (r.status) e.statuses.add(r.status);
    for (const k of u.searchParams.keys()) e.params.add(k);
    if (e.samples.length < 3) e.samples.push(r.url);
    if (r.wallTime) e.times.push(r.wallTime);
    const h = r.responseHeaders || {};
    for (const [hk, hv] of Object.entries(h)) {
      const lk = hk.toLowerCase();
      if (lk === 'polling-interval') e.pollingIntervalHeader.add(hv);
      if (lk === 'cache-control') e.cacheControl.add(hv);
      if (lk === 'content-type') e.contentType.add(String(hv).split(';')[0]);
    }
    for (const hk of Object.keys(r.requestHeaders || {})) {
      // Cookie is added after requestWillBeSent, so it is never in this map and
      // its absence here says nothing about whether the call was authenticated.
      if (/^x-|^authorization$/i.test(hk)) e.reqHeaders.add(hk.toLowerCase());
    }
    if (r.postData && e.postDatas.length < 2) e.postDatas.push(r.postData.slice(0, 600));
    const st = r.initiator && r.initiator.stack;
    if (st && st.callFrames && st.callFrames[0]) {
      const f = st.callFrames.find((c) => c.url) || st.callFrames[0];
      if (f.url) e.initiators.add(f.url.split('/').pop().slice(0, 60));
    } else if (r.initiator && r.initiator.url) {
      e.initiators.add(r.initiator.url.split('/').pop().slice(0, 60));
    }
    if (r.bodyFile && e.bodies.length < 3) e.bodies.push(path.join(r._dir, 'bodies', r.bodyFile));
  }

  const list = [...endpoints.values()].sort((a, b) => b.count - a.count);
  for (const e of list) {
    e.statuses = [...e.statuses];
    e.params = [...e.params].slice(0, 25);
    e.pollingIntervalHeader = [...e.pollingIntervalHeader];
    e.cacheControl = [...e.cacheControl].slice(0, 4);
    e.contentType = [...e.contentType];
    e.initiators = [...e.initiators];
    e.reqHeaders = [...e.reqHeaders];
    // A median gap is a poll interval only within one capture: across merged
    // directories the gap between two page loads reads as a cadence.
    if (e.times.length > 2) {
      const t = e.times.slice().sort((a, b) => a - b);
      const gaps = t.slice(1).map((v, i) => +(v - t[i]).toFixed(1)).filter((g) => g > 0);
      if (gaps.length) {
        gaps.sort((a, b) => a - b);
        e.medianGapSeconds = gaps[Math.floor(gaps.length / 2)];
      }
    }
    delete e.times;
  }
  console.log(JSON.stringify(list, null, 2));
}

main();
