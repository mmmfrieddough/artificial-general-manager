'use strict';
/**
 * INIT blob decoder.
 *
 * This is the only way to rebuild the board mid-draft: REST reports nothing
 * until the draft completes (§4.1), so a freshly started or crashed agent has
 * no other source for which players are already gone.
 *
 * The layout in earlier versions of the research document — "base64 of
 * big-endian int32 words, 25-word (100-byte) pick records" — was wrong on both
 * the record size and the unit, which is why every decode attempt returned
 * nonsense. Records are **45 bytes**, are **not** word-aligned, and each begins
 * with the league id acting as a marker:
 *
 *   +0   int32   leagueId          (record marker)
 *   +4   int32   teamId
 *   +8   int32   overall pick number
 *   +12  int32   playerId
 *   +16  int32   roster slot index, 1..16 (§6.7)
 *   +24  int32   -1  (sentinel, unvarying)
 *   +32  int32   high byte 1 = picked by this account, 3 = autopick/assigned
 *
 * The blob also contains other record types sharing the same marker at
 * different strides; those are ignored here. Only fields validated against a
 * known board are read.
 */

const RECORD_BYTES = 45;
const OFF = { league: 0, team: 4, overall: 8, player: 12, slot: 16, sentinel: 24, source: 32 };

/**
 * @param b64      the INIT payload
 * @param leagueId numeric league id, used as the record marker
 */
function decodeInit(b64, leagueId) {
  let buf;
  try {
    buf = Buffer.from(b64, 'base64');
  } catch {
    return null;
  }

  // Every position where the league id appears is a candidate record start.
  const marks = [];
  for (let i = 0; i + 4 <= buf.length; i += 1) {
    if (buf.readInt32BE(i) === leagueId) marks.push(i);
  }
  if (!marks.length) return null;

  const picks = [];
  const seen = new Set();
  for (const at of marks) {
    if (at + RECORD_BYTES > buf.length) continue;
    // A pick record is identified by its sentinel and a plausible slot; other
    // record types share the marker but not this shape.
    if (buf.readInt32BE(at + OFF.sentinel) !== -1) continue;
    const slot = buf.readInt32BE(at + OFF.slot);
    const teamId = buf.readInt32BE(at + OFF.team);
    const overall = buf.readInt32BE(at + OFF.overall);
    const playerId = buf.readInt32BE(at + OFF.player);
    if (slot < 1 || slot > 32) continue;
    if (teamId < 1 || teamId > 32) continue;
    if (overall < 1 || overall > 1000) continue;
    if (playerId === 0) continue;
    if (seen.has(overall)) continue;
    seen.add(overall);
    picks.push({
      overall, teamId, playerId, slot,
      byThisAccount: (buf.readInt32BE(at + OFF.source) >>> 24) === 1,
      at,
    });
  }

  picks.sort((a, b) => a.overall - b.overall);
  return { recordCount: picks.length, filled: picks, bytes: buf.length };
}

module.exports = { decodeInit, RECORD_BYTES, OFF };
