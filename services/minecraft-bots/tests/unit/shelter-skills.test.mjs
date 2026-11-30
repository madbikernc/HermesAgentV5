// Version: 1.0.0
//
// Unit checks: shelter-skills.js (1.0.0), new. MINECRAFT_BOTS_RESTART_PLAN.md Phase 38 -- real
// shelter building/repair capability; shelter.js only ever detected one. shelter-skills.js is
// safely importable directly the same way skills.js already is (go-to-surface.test.mjs's own
// header has the confirmation this project relies on).
//
// Scope: buildShelter/repairShelter call deep into shelter.js's own flood-fill detection
// (shelterRoomsNear) and skills.js's placeBlock once past their own guard clauses -- faithfully
// mocking that flood-fill would mean rebuilding shelter.js's own algorithm, so this file checks
// what's actually checkable without it: guard clauses reachable with an empty bot.findBlocks
// (shelterRoomsNear then trivially returns no rooms, matching the common "no shelter built yet"
// case), the two pure/semi-pure exported helpers (neededWallBlocks, footprintIsClear), and real
// source-scan tests for ordering too deep to mock (same precedent as progression-skills.test.mjs's
// own between()).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/shelter-skills.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { Vec3 } from 'vec3';
import { buildShelter, repairShelter, neededWallBlocks, footprintIsClear } from '../../shelter-skills.js';

const src = await readFile(fileURLToPath(new URL('../../shelter-skills.js', import.meta.url)), 'utf8');

function makeBot({ itemCounts = {} } = {}) {
  const itemsList = Object.entries(itemCounts).map(([name, count]) => ({ name, count }));
  return {
    output: '',
    inventory: { items: () => itemsList },
    findBlocks: () => [], // no doors anywhere -- shelterRoomsNear trivially finds nothing
    spawnPoint: new Vec3(0, 64, 0),
    entity: { position: new Vec3(0, 64, 0) },
  };
}

test('buildShelter: refuses without a held door, before ever searching for a site', async () => {
  const bot = makeBot({ itemCounts: { cobblestone: 200 } });
  const result = await buildShelter(bot, { at: { x: 10, y: 64, z: 10 } });
  assert.equal(result, false);
  assert.match(bot.output, /need a door/i);
});

test('buildShelter: refuses with a door but not enough of one wall material', async () => {
  const bot = makeBot({ itemCounts: { oak_door: 1, cobblestone: 5 } });
  const result = await buildShelter(bot, { at: { x: 10, y: 64, z: 10 } });
  assert.equal(result, false);
  assert.match(bot.output, /need about \d+ building blocks/i);
});

test('repairShelter: refuses when no shelter is found nearby', async () => {
  const bot = makeBot({ itemCounts: { cobblestone: 64 } });
  const result = await repairShelter(bot);
  assert.equal(result, false);
  assert.match(bot.output, /no shelter found nearby/i);
});

test('neededWallBlocks: a 4x5x3 room with one door gap needs exactly 148 blocks', () => {
  assert.equal(neededWallBlocks(new Vec3(0, 64, 0)), 148);
});

test('footprintIsClear: an ordinary flat grass footprint with real headroom is clear', () => {
  const blocks = {};
  const corner = new Vec3(0, 64, 0);
  for (let dx = 0; dx < 4; dx++) {
    for (let dz = 0; dz < 5; dz++) {
      blocks[`${corner.x + dx},${corner.y - 1},${corner.z + dz}`] = { name: 'grass_block', boundingBox: 'block' };
    }
  }
  const bot = { blockAt: (pos) => blocks[`${pos.x},${pos.y},${pos.z}`] ?? { name: 'air', boundingBox: 'empty' } };
  assert.equal(footprintIsClear(bot, corner), true);
});

test('footprintIsClear: lava anywhere in the footprint is rejected', () => {
  const corner = new Vec3(0, 64, 0);
  const bot = {
    blockAt: (pos) => {
      if (pos.x === corner.x + 1 && pos.y === corner.y - 1 && pos.z === corner.z + 1) return { name: 'grass_block', boundingBox: 'block' };
      if (pos.x === corner.x + 2 && pos.y === corner.y && pos.z === corner.z + 2) return { name: 'lava', boundingBox: 'empty' };
      return { name: 'grass_block', boundingBox: 'block' };
    },
  };
  assert.equal(footprintIsClear(bot, corner), false);
});

test('buildShelter: refreshes the dig-protection cache and verifies the seal BEFORE attempting the bed', () => {
  // The structural seal check must not depend on whether placing the bed succeeds -- found live:
  // a bed placement that wandered outside a small room must not be conflated with the shell's
  // own integrity, which holesIn()/shelterRoomsNear() never look at the bed for anyway.
  const body = between(src, 'export async function buildShelter', 'export async function repairShelter');
  const placeDoorIdx = body.indexOf('await placeBlock(bot, doorItem.name');
  const refreshIdx = body.indexOf('refreshLivingSpace(bot, corner)');
  const sealCheckIdx = body.indexOf('const room = shelterRoomsNear');
  const bedIdx = body.indexOf('await placeBed(bot, corner');
  assert(placeDoorIdx >= 0 && refreshIdx > placeDoorIdx && sealCheckIdx > refreshIdx && bedIdx > sealCheckIdx,
    'must place, refresh the dig-protection cache, verify the seal, then attempt the bed -- in that order');
});

test('repairShelter: checks for holes before checking for material, and patches before refreshing', () => {
  const body = between(src, 'export async function repairShelter', undefined);
  const damagedIdx = body.indexOf('const damaged = rooms.filter');
  const materialIdx = body.indexOf('const wallMaterial = bestHeldWallMaterial');
  const patchIdx = body.indexOf('const ok = await placeBlock');
  const refreshIdx = body.indexOf('refreshLivingSpace(bot, point)');
  assert(damagedIdx >= 0 && materialIdx > damagedIdx && patchIdx > materialIdx && refreshIdx > patchIdx,
    'must find real damage, then check material, then patch, then refresh -- in that order');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = end ? source.indexOf(end, from + start.length) : source.length;
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
