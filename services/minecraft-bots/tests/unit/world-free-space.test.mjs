// Version: 1.1.0
// 1.1.0 (2026-12-02, fleet health check): new cases for getNearestFreeSpace()'s minDistance
// parameter (world.js 1.3.0) -- see its own header for the live bug this closes (placeBed
// failing "Could not find a clear, open spot" in a completely open room, because the nearest
// free cell to wherever the bot stands is always within a block or two of her by definition).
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

function makeBot(blocksByPos, candidatePositions, entityPosition = new Vec3(0, 64, 0)) {
  return {
    findBlocks: () => candidatePositions,
    entity: { position: entityPosition },
    blockAt(pos) {
      return blocksByPos[`${pos.x},${pos.y},${pos.z}`] ?? { name: 'air', boundingBox: 'empty', drops: [], diggable: false };
    },
  };
}

function groundAt(corner, size) {
  const blocks = {};
  for (let x = 0; x < size; x++) for (let z = 0; z < size; z++) {
    blocks[`${corner.x + x},${corner.y - 1},${corner.z + z}`] = { name: 'stone', drops: ['stone'], diggable: true };
  }
  return blocks;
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

test('getNearestFreeSpace: with minDistance, a candidate too close to the bot is skipped in favour of a farther one', () => {
  const near = new Vec3(0, 64, 0); // 0 blocks from where the bot stands -- too close to place into
  const far = new Vec3(5, 64, 0); // 5 blocks off -- clear of her own hitbox
  const blocks = { ...groundAt(near, 2), ...groundAt(far, 2) };
  const bot = makeBot(blocks, [near, far], new Vec3(0, 64, 0));
  assert.equal(getNearestFreeSpace(bot, 2, 8), near, 'minDistance defaults to 0 -- the nearest match still wins');
  assert.deepEqual(getNearestFreeSpace(bot, 2, 8, 2), far, 'with minDistance=2, the too-close candidate is skipped for the next genuinely clear one');
});

test('getNearestFreeSpace: with minDistance, nothing within range still returns undefined, not a too-close fallback', () => {
  const near = new Vec3(0, 64, 0);
  const bot = makeBot(groundAt(near, 2), [near], new Vec3(0, 64, 0));
  assert.equal(getNearestFreeSpace(bot, 2, 8, 2), undefined, 'the one candidate is too close and there is no farther one to fall back to');
});
