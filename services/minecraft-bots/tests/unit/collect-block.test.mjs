// Version: 1.0.0
//
// Unit checks: skills.js's collectBlock() (1.11.0). MINECRAFT_BOTS_RESTART_PLAN.md Phase 44 --
// found live via tests/live.test.mjs's "exposed stone is mined before nearer buried stone"
// scenario: once Phase 43's fail-fast fix stopped masking it with an infinite hang, this
// scenario started failing for real. Reproduced with a raw probe bot (aroundprobe.mjs): the
// "buried" stone sits dead-center in a solid 3x3x3 dirt cube with zero exposed faces, nearer in
// raw distance than the fully-exposed "open" stone -- collectBlock() fetched only that single
// nearest candidate with no fallback, so it always tried (and failed on) the buried one.
// skills.js is safely importable directly (go-to-surface.test.mjs's own header has the
// confirmation this project relies on).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/collect-block.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import Vec3 from 'vec3';
import { isBlockBuried, matchesPosition } from '../../skills.js';

const src = await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8');

function makeBot(solidPositions) {
  const solid = new Set(solidPositions.map((p) => `${p.x},${p.y},${p.z}`));
  return {
    blockAt(pos) {
      if (solid.has(`${pos.x},${pos.y},${pos.z}`)) return { boundingBox: 'block' };
      return { boundingBox: 'empty' };
    },
  };
}

test('isBlockBuried: true when all 6 face-adjacent neighbors are solid', () => {
  const center = { x: 2002, y: 202, z: 2002 };
  const neighbors = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]
    .map(([dx, dy, dz]) => new Vec3(center.x + dx, center.y + dy, center.z + dz));
  const bot = makeBot(neighbors);
  assert.equal(isBlockBuried(bot, { position: center }), true);
});

test('isBlockBuried: false when even one face is open (the real "exposed stone" case)', () => {
  const center = { x: 2007, y: 201, z: 2000 };
  const bot = makeBot([]); // every neighbor reads as empty/air
  assert.equal(isBlockBuried(bot, { position: center }), false);
});

test('isBlockBuried: a missing/unloaded neighbor counts as open, not buried', () => {
  const center = { x: 0, y: 0, z: 0 };
  const bot = { blockAt: () => null };
  assert.equal(isBlockBuried(bot, { position: center }), false);
});

test('collectBlock: fetches a pool of candidates, not just the single nearest one', () => {
  const body = between(src, 'export async function collectBlock', 'export async function pickupNearbyItems');
  assert.match(body, /getNearestBlocksWhere\(bot, \(block\) => \{[\s\S]*?\}, 64, MINING_CANDIDATE_POOL\)/,
    'must request more than 1 candidate, or there is nothing to fall back to');
  const poolMatch = src.match(/const MINING_CANDIDATE_POOL = (\d+);/);
  assert(poolMatch && Number(poolMatch[1]) > 1, 'MINING_CANDIDATE_POOL must be more than 1');
});

test('collectBlock: tries exposed candidates before fully-buried ones', () => {
  const body = between(src, 'export async function collectBlock', 'export async function pickupNearbyItems');
  assert.match(body, /candidates\.sort\(\(a, b\) => Number\(isBlockBuried\(bot, a\)\) - Number\(isBlockBuried\(bot, b\)\)\)/,
    'buried (true=1) candidates must sort after exposed (false=0) ones');
});

test('collectBlock: a candidate that throws is excluded from retry and the next candidate is tried, not abandoned', () => {
  const body = between(src, 'export async function collectBlock', 'export async function pickupNearbyItems');
  const catchIdx = body.indexOf('} catch (err) {');
  assert(catchIdx >= 0, 'catch block not found');
  const pushIdx = body.indexOf('failedPositions.push(block.position);', catchIdx);
  const continueIdx = body.indexOf('continue;', pushIdx);
  assert(pushIdx > catchIdx && continueIdx > pushIdx,
    'a failed candidate must be recorded then the inner loop must continue to the next candidate');
  // failedPositions must also be consulted by the NEXT unit's own candidate fetch, so num>1 never
  // re-tries a position already known bad within the same call.
  assert.match(body, /matchesPosition\(block\.position, failedPositions\)/);
});

test('matchesPosition: a missing position (mineflayer\'s own provisional pre-match block) is treated as not-excluded, not thrown', () => {
  assert.equal(matchesPosition(undefined, [{ x: 1, y: 2, z: 3 }]), false);
  assert.equal(matchesPosition(null, [{ x: 1, y: 2, z: 3 }]), false);
});

test('matchesPosition: still matches correctly once a real position is present', () => {
  assert.equal(matchesPosition({ x: 1, y: 2, z: 3 }, [{ x: 1, y: 2, z: 3 }]), true);
  assert.equal(matchesPosition({ x: 1, y: 2, z: 3 }, [{ x: 9, y: 9, z: 9 }]), false);
  assert.equal(matchesPosition({ x: 1, y: 2, z: 3 }, null), false);
});

test('collectBlock: a stale (now-null) candidate from getNearestBlocksWhere is filtered out before use', () => {
  const body = between(src, 'export async function collectBlock', 'export async function pickupNearbyItems');
  const fetchIdx = body.indexOf('getNearestBlocksWhere(bot');
  const filterIdx = body.indexOf('.filter(Boolean)', fetchIdx);
  const sortIdx = body.indexOf('candidates.sort(', fetchIdx);
  assert(fetchIdx >= 0 && filterIdx > fetchIdx && sortIdx > filterIdx,
    'nulls must be filtered out of the candidate pool before isBlockBuried (via sort) ever reads one');
});

test('collectBlock: NoChests still gives up entirely rather than trying another candidate', () => {
  const body = between(src, 'export async function collectBlock', 'export async function pickupNearbyItems');
  const noChestsIdx = body.indexOf('err.name === "NoChests"');
  const giveUpIdx = body.indexOf('giveUp = true;', noChestsIdx);
  assert(noChestsIdx >= 0 && giveUpIdx > noChestsIdx, 'NoChests must set the give-up flag, not just log and fall through');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = source.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
