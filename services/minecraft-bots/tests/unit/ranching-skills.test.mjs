// Version: 1.0.0
//
// Unit checks: ranching-skills.js (1.0.0), new. MINECRAFT_BOTS_RESTART_PLAN.md Phase 39 -- real
// pen/herding/breeding capability; nothing like it existed before. ranching-skills.js is safely
// importable directly the same way skills.js already is (go-to-surface.test.mjs's own header has
// the confirmation this project relies on).
//
// Scope: buildPen/herdToPen/breedAnimals call deep into real mineflayer/pathfinder machinery and
// world-memory.js's real network calls (findNearby/recordSightingIfNotable) once past their own
// guard clauses -- faithfully mocking all of that would mean rebuilding both, so this file checks
// each function's own real-state guard clauses and the one pure helper exported for direct
// testing (penRingCells). The "no known pen" guard still makes a real network call to
// hermes-memory (same precedent as smelt-fuel.test.mjs's own benign "401" observation) -- it
// fails fast/times out and findNearby() returns null, exactly the case this test wants, not
// something this file works around by mocking fetch.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/ranching-skills.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Vec3 } from 'vec3';
import { buildPen, herdToPen, breedAnimals, penRingCells } from '../../ranching-skills.js';

function makeBot({ itemCounts = {}, entities = {} } = {}) {
  const itemsList = Object.entries(itemCounts).map(([name, count]) => ({ name, count }));
  return {
    output: '',
    inventory: { items: () => itemsList },
    entities,
    entity: { position: new Vec3(0, 64, 0) },
  };
}

test('penRingCells: a 5x5 pen has exactly 16 perimeter cells (4*size - 4)', () => {
  const cells = penRingCells(new Vec3(0, 64, 0), 5);
  assert.equal(cells.length, 16);
});

test('penRingCells: every cell sits on the ring, none in the interior', () => {
  const center = new Vec3(0, 64, 0);
  const half = 2;
  for (const cell of penRingCells(center, 5)) {
    const dx = Math.abs(cell.x - center.x), dz = Math.abs(cell.z - center.z);
    assert(dx === half || dz === half, `cell ${cell} is not on the ring`);
  }
});

test('buildPen: refuses an unknown species before ever checking materials', async () => {
  const bot = makeBot({ itemCounts: { oak_fence: 100, oak_fence_gate: 1 } });
  const result = await buildPen(bot, 'enderman');
  assert.equal(result, false);
  assert.match(bot.output, /don't know how to pen/i);
});

test('buildPen: refuses with a known species but not enough fence', async () => {
  const bot = makeBot({ itemCounts: { oak_fence: 2, oak_fence_gate: 1 } });
  const result = await buildPen(bot, 'cow', 5);
  assert.equal(result, false);
  assert.match(bot.output, /need 15 fence and a gate/i);
});

test('herdToPen: refuses an unknown species before ever looking for a pen', async () => {
  const bot = makeBot({ itemCounts: { wheat: 5 } });
  const result = await herdToPen(bot, 'enderman');
  assert.equal(result, false);
  assert.match(bot.output, /don't know how to herd/i);
});

test('herdToPen: with no known pen, refuses clearly rather than silently building one', async () => {
  const bot = makeBot({ itemCounts: { wheat: 5 } });
  const result = await herdToPen(bot, 'cow');
  assert.equal(result, false);
  assert.match(bot.output, /no known pen nearby/i);
});

test('breedAnimals: refuses an unknown species before checking feed or nearby animals', async () => {
  const bot = makeBot({});
  const result = await breedAnimals(bot, 'enderman');
  assert.equal(result, false);
  assert.match(bot.output, /don't know how to breed/i);
});

test('breedAnimals: refuses with fewer than 2 feed items held', async () => {
  const bot = makeBot({ itemCounts: { wheat: 1 } });
  const result = await breedAnimals(bot, 'cow');
  assert.equal(result, false);
  assert.match(bot.output, /need at least 2 wheat/i);
});

test('breedAnimals: refuses with fewer than 2 adults nearby, even with plenty of feed', async () => {
  const cow = { id: 1, name: 'cow', position: new Vec3(1, 64, 0), metadata: [, , , , , , , , , , , , , , , , 0] };
  const bot = makeBot({ itemCounts: { wheat: 10 }, entities: { 1: cow } });
  const result = await breedAnimals(bot, 'cow');
  assert.equal(result, false);
  assert.match(bot.output, /need at least 2 adult cow/i);
});
