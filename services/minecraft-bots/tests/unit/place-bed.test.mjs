// Version: 1.1.0
// 1.1.0 (2026-12-02, fleet health check): new source-scan case for the minDistance=2 fix
// (world.js 1.3.0/skills.js 1.12.3) -- a live "Could not find a clear, open spot" failure in a
// completely open room was root-caused to getNearestFreeSpace() always returning the literal
// nearest cell, so placeBed must ask it to skip anything too close rather than take-and-retry.
//
// Unit checks: skills.js's placeBed() (1.8.0), new. MINECRAFT_BOTS_RESTART_PLAN.md Phase 37 --
// goToBed() only ever walked to an EXISTING bed; nothing placed one. skills.js is safely
// importable directly (go-to-surface.test.mjs's own header has the confirmation this project
// relies on).
//
// Scope: the site search/placement loop calls deep into real mineflayer machinery
// (world.getNearestFreeSpace's own bot.findBlocks, placeBlock's own placement mechanics) once past
// its own guard clause -- faithfully mocking all of that would mean rebuilding mineflayer, so this
// file checks the guard clause directly and reads the real source for the two orderings that
// matter (same precedent as this project's other source-scan tests, e.g.
// progression-skills.test.mjs's own between()).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/place-bed.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { placeBed } from '../../skills.js';

const src = await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8');

test('placeBed: refuses outright with no *_bed item held, instead of searching for a site', async () => {
  const bot = { output: '', inventory: { items: () => [{ name: 'oak_planks', count: 10 }] } };
  const result = await placeBed(bot);
  assert.equal(result, false);
  assert.match(bot.output, /don't have a bed to place/i);
});

test('placeBed: re-checks for an occupying entity fresh on every attempt, not once outside the loop', () => {
  const body = between(src, 'export async function placeBed', 'export async function tillAndSow');
  const loopIdx = body.indexOf('for (const distance of');
  const occupiedIdx = body.indexOf('const occupied = world.getNearbyEntities');
  const placeIdx = body.indexOf('const placed = await placeBlock');
  assert(loopIdx >= 0 && occupiedIdx > loopIdx && placeIdx > occupiedIdx,
    'the occupancy re-check must be inside the retry loop, before placing');
});

test('placeBed: verifies success by finding a real neighbour that became a bed, not by trusting placeBlock alone', () => {
  const body = between(src, 'export async function placeBed', 'export async function tillAndSow');
  const placeIdx = body.indexOf('const placed = await placeBlock');
  const otherHalfIdx = body.indexOf('const otherHalf = BED_NEIGHBOUR_OFFSETS');
  assert(placeIdx >= 0 && otherHalfIdx > placeIdx, 'must check for the real second half after placing, not just the placeBlock return value');
});

test('placeBed: asks getNearestFreeSpace for a spot at least 2 blocks off, not the literal nearest', () => {
  const body = between(src, 'export async function placeBed', 'export async function tillAndSow');
  assert.match(body, /world\.getNearestFreeSpace\(bot, 2, distance, 2\)/,
    'minDistance=2 must be passed through, so a too-close cell is skipped in the search itself');
  assert.doesNotMatch(body, /steppedAway/,
    'the old take-nearest-then-step-3-blocks-and-retry workaround is retired -- it only fixed a cramped room, ' +
    'and failed outright in a wide-open one, where the nearest free cell is always within a block or two of her');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = source.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
