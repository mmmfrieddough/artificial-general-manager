'use strict';
/**
 * Credential and draft-session bootstrap.
 *
 * Cookies live in a Playwright persistent profile. Chromium locks the profile
 * while a recorder holds it, so we copy the profile before reading. Nothing is
 * written to disk in cleartext beyond the process's own runtime memory unless
 * --dump is passed explicitly.
 */

const fs = require('fs');
const os = require('os');
const path = require('path');

const HERE = path.join(__dirname, '..');
const READS = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl';
const API_HEADERS = {
  'x-fantasy-platform': 'kona-PROD',
  'x-fantasy-source': 'kona',
  accept: 'application/json',
};

/** Copy a profile so we can read cookies while another Chromium holds the lock. */
function snapshotProfile(profileDir) {
  const dest = fs.mkdtempSync(path.join(os.tmpdir(), 'espn-profile-'));
  fs.cpSync(profileDir, dest, { recursive: true, force: true });
  for (const lock of ['SingletonLock', 'SingletonCookie', 'SingletonSocket']) {
    fs.rmSync(path.join(dest, lock), { force: true });
  }
  return dest;
}

/** Pull the ESPN auth cookies out of a persistent profile. */
async function readCookies(profileDir = path.join(HERE, 'profile')) {
  const { chromium } = require('playwright');
  const copy = snapshotProfile(profileDir);
  let ctx;
  try {
    ctx = await chromium.launchPersistentContext(copy, { headless: true });
    const jar = await ctx.cookies([
      'https://fantasy.espn.com',
      'https://www.espn.com',
      'https://fantasydraft.espn.com',
    ]);
    const wanted = new Map();
    for (const c of jar) {
      if (!wanted.has(c.name)) wanted.set(c.name, c.value);
    }
    const swidRaw = wanted.get('SWID');
    if (!swidRaw) throw new Error('no SWID cookie in profile — log in with record.js first');

    const cookieHeader = jar
      .filter((c) => /espn/i.test(c.domain))
      .map((c) => `${c.name}=${c.value}`)
      .join('; ');

    return { swid: decodeURIComponent(swidRaw), cookieHeader };
  } finally {
    if (ctx) await ctx.close().catch(() => {});
    fs.rmSync(copy, { recursive: true, force: true });
  }
}

function espnFetch(url, cookieHeader, opts = {}) {
  return fetch(url, {
    ...opts,
    headers: {
      ...API_HEADERS,
      cookie: cookieHeader,
      origin: 'https://fantasy.espn.com',
      referer: 'https://fantasy.espn.com/',
      ...(opts.headers || {}),
    },
  });
}

/**
 * draftSecurity is stable rather than single-use and may be negative
 * (espn-draft-api.md §2.2), so it is parsed as a signed integer.
 */
async function draftSecurity({ leagueId, teamId, season, cookieHeader }) {
  const url = `${READS}/seasons/${season}/segments/0/leagues/${leagueId}/teams/${teamId}/draftSecurity`;
  const res = await espnFetch(url, cookieHeader);
  const text = (await res.text()).trim();
  if (!res.ok) throw new Error(`draftSecurity ${res.status}: ${text.slice(0, 200)}`);
  if (!/^-?\d+$/.test(text)) throw new Error(`draftSecurity returned non-integer: ${text.slice(0, 200)}`);
  return parseInt(text, 10);
}

/**
 * Build the composite draft token. The SWID braces must stay UNENCODED in the
 * query string — percent-encoding them makes the server answer the upgrade with
 * HTTP 200 and close 1006 (§2.2). Everything here therefore does raw string
 * concatenation instead of URLSearchParams, which would encode them.
 */
function joinUrl({ leagueId, teamId, swid, security }) {
  const token = `1:${leagueId}:${teamId}:${swid}:${security}`;
  const nocache = Math.floor(Math.random() * 1e6);
  return {
    token,
    url:
      `wss://fantasydraft.espn.com/game-1/league-${leagueId}/JOIN` +
      `?1=1&2=${leagueId}&3=${teamId}&4=${swid}&5=${token}` +
      `&6=false&7=false&8=KONA&nocache=${nocache}`,
  };
}

function httpVerbUrl({ leagueId, verb, args = [], token }) {
  const params = args.map((a, i) => `${i + 1}=${encodeURIComponent(a)}`).join('&');
  return (
    `https://fantasydraft.espn.com/game-1/league-${leagueId}/${verb}` +
    `?${params}${params ? '&' : ''}token=${token}`
  );
}

async function bootstrap({ leagueId, teamId, season = '2026', profileDir }) {
  const { swid, cookieHeader } = await readCookies(profileDir);
  const security = await draftSecurity({ leagueId, teamId, season, cookieHeader });
  const { url, token } = joinUrl({ leagueId, teamId, swid, security });
  return { swid, cookieHeader, security, token, url, leagueId, teamId, season };
}

module.exports = {
  READS, API_HEADERS,
  readCookies, draftSecurity, joinUrl, httpVerbUrl, espnFetch, bootstrap, snapshotProfile,
};
