// Version: 1.0.0
//
// Unit checks: skills.js's harvestRipeCrops()/startFarmPlot() (1.9.0), new. MINECRAFT_BOTS_RESTART_PLAN.md
// Phase 40 -- tillAndSow() already existed but was model-unreachable; ripe-only harvest/replant had
// no equivalent at all. skills.js is safely importable directly (go-to-surface.test.mjs's own
// header has the confirmation this project relies on).
//
// Scope: both functions call deep into real mineflayer machinery (bot.findBlocks' own matching-
// function semantics, tillAndSow's own equip/till/plant sequence) once past their own guard
// clauses -- faithfully mocking all of that would mean rebuilding mineflayer, so this file checks
// the real-state guards reachable with an empty bot.findBlocks, and reads the real source for the
// two orderings/facts that matter (same precedent as this project's other source-scan tests).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/farming-skills.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { Vec3 } from 'vec3';
import { harvestRipeCrops, startFarmPlot } from '../../skills.js';

const src = await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8');

test('harvestRipeCrops: refuses cleanly when nothing ripe is found nearby', async () => {
  const bot = { output: '', findBlocks: () => [] };
  const result = await harvestRipeCrops(bot);
  assert.equal(result, false);
  assert.match(bot.output, /no ripe crops found/i);
});

test('startFarmPlot: refuses when no suitable ground is found anywhere nearby, never attempting to till', async () => {
  const bot = {
    output: '',
    entity: { position: new Vec3(0, 64, 0) },
    blockAt: () => ({ name: 'stone', boundingBox: 'block' }),
    findBlocks: () => [], // no water nearby either, so there is no fallback candidate
  };
  const result = await startFarmPlot(bot, 'wheat_seeds', 2, 2);
  assert.equal(result, false);
  assert.match(bot.output, /could not plant wheat_seeds anywhere/i);
});

test('harvestRipeCrops: beetroot ripens at age 3, not wheat/carrots/potatoes\' 7', () => {
  const body = between(src, 'const CROP_MAX_AGE', ';');
  assert.match(body, /beetroots:\s*3/);
  assert.match(body, /wheat:\s*7/);
});

test('harvestRipeCrops: picks up a broken crop\'s drops before ever trying to replant it', () => {
  const body = between(src, 'export async function harvestRipeCrops', 'export async function startFarmPlot');
  const breakIdx = body.indexOf('await breakBlockAt(bot, x, y, z)');
  const pickupIdx = body.indexOf('await pickupNearbyItems(bot)');
  const replantIdx = body.indexOf('await tillAndSow(bot, x, y - 1, z, seed)');
  assert(breakIdx >= 0 && pickupIdx > breakIdx && replantIdx > pickupIdx,
    'must break, pick up the drops, then attempt to replant -- in that order');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = source.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
