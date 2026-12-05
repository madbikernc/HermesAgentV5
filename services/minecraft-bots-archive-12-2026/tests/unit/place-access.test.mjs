// Version: 1.0.0
//
// Unit checks: skills.js's placeBlock() (1.7.2). MINECRAFT_BOTS_RESTART_PLAN.md Phase 36 -- found
// porting tests/live.test.mjs's own "won't set a furnace on a chest lid" scenario that the real
// placement path never consulted shelter.js's wouldBlockAccess() at all. skills.js is safely
// importable directly (go-to-surface.test.mjs's own header has the confirmation this project
// relies on).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/place-access.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { placeBlock } from '../../skills.js';

const src = await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8');

function makeBot(blocksByPos) {
  return {
    output: '',
    livingSpace: null,
    blockAt(pos) {
      return blocksByPos[`${pos.x},${pos.y},${pos.z}`] ?? { name: 'air', boundingBox: 'empty' };
    },
  };
}

test('placeBlock: refuses to seal a chest lid, before ever touching inventory/cheat logic', async () => {
  const bot = makeBot({ '5,10,5': { name: 'chest', position: { x: 5, y: 10, z: 5 }, boundingBox: 'block' } });
  const result = await placeBlock(bot, 'furnace', 5, 11, 5);
  assert.equal(result, false);
  assert.match(bot.output, /would block the lid of chest/);
});

test('placeBlock: the access check runs before the cheat-mode branch, so it applies either way', () => {
  const body = between(src, 'export async function placeBlock', 'export async function equip');
  const checkIdx = body.indexOf('wouldBlockAccess(bot, target_dest');
  const cheatIdx = body.indexOf('bot.modes.isOn("cheat")');
  assert(checkIdx >= 0 && cheatIdx > checkIdx, 'the access check must run before the cheat-mode shortcut');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = source.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
