// Version: 1.0.0
//
// Unit checks: world.js's getNearestFreeSpace() (1.2.0). MINECRAFT_BOTS_RESTART_PLAN.md Phase 39
// -- found relying on this for a pen's 5x5 site search that its own "top is air" check was a
// no-op (`!top.name == "air"`, real operator precedence always false), carried over from the
// original Mindcraft port. Only ever observable for size > 1 (a non-primary cell in the
// footprint), which is exactly the new reliance this phase adds.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/world-free-space.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Vec3 } from 'vec3';
import { getNearestFreeSpace } from '../../world.js';

function makeBot(blocksByPos, candidatePositions) {
  return {
    findBlocks: () => candidatePositions,
    blockAt(pos) {
      return blocksByPos[`${pos.x},${pos.y},${pos.z}`] ?? { name: 'air', boundingBox: 'empty', drops: [], diggable: false };
    },
  };
}

test('getNearestFreeSpace: a real non-air cell elsewhere in the footprint is rejected, not falsely accepted', () => {
  const corner = new Vec3(0, 64, 0);
  const blocks = {};
  for (let x = 0; x < 2; x++) for (let z = 0; z < 2; z++) {
    blocks[`${corner.x + x},${corner.y - 1},${corner.z + z}`] = { name: 'stone', drops: ['stone'], diggable: true };
  }
  blocks[`${corner.x + 1},${corner.y},${corner.z + 1}`] = { name: 'cobblestone', drops: ['cobblestone'], diggable: true };
  const bot = makeBot(blocks, [corner]);
  assert.equal(getNearestFreeSpace(bot, 2, 8), undefined, 'must not accept a footprint with a non-air cell in it');
});

test('getNearestFreeSpace: a genuinely clear footprint is accepted', () => {
  const corner = new Vec3(0, 64, 0);
  const blocks = {};
  for (let x = 0; x < 2; x++) for (let z = 0; z < 2; z++) {
    blocks[`${corner.x + x},${corner.y - 1},${corner.z + z}`] = { name: 'stone', drops: ['stone'], diggable: true };
  }
  const bot = makeBot(blocks, [corner]);
  assert.equal(getNearestFreeSpace(bot, 2, 8), corner);
});
