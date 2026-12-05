// Version: 1.0.0
//
// Unit checks: skills.js 1.12.4's reachability-check fix for the "Event windowOpen did not fire
// within timeout of 20000ms" failures seen live (25 craftRecipe, 2 smeltItem, 2 upgradeToIron, 1
// viewChest, in 4.5h on the freshly reinitialized world). craftRecipe/smeltItem/viewChest each
// discarded the result of their own pre-interact navigation call and fell through to
// bot.craft()/bot.openFurnace()/bot.openContainer() regardless of whether the approach actually
// succeeded -- goToNearestBlock itself had the same bug one layer down (always `return true`
// regardless of its own goToPosition call's real result).
//
// Same style as craft-chain.test.mjs's own precedent: craftRecipe/smeltItem/viewChest depend on a
// wide mc.*/world.*/bot.* surface this project's established style doesn't mock -- these are
// source-scan checks on the real control-flow shape, confirmed against the actual function body.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/window-open-reachability.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const src = (await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8')).replace(/\r\n/g, '\n');

test('goToNearestBlock: propagates the navigation result rather than always returning true', () => {
  const start = src.indexOf('export async function goToNearestBlock');
  assert(start >= 0, 'goToNearestBlock not found');
  const end = src.indexOf('\n}', src.indexOf('Navigating...', start));
  const body = src.slice(start, end);
  assert.doesNotMatch(body, /\n\s*return true;\s*\n\}/,
    'must not unconditionally return true after navigating -- propagate goToPosition\'s own result');
  assert.match(body, /return await goToPosition\(/, 'must return goToPosition\'s own result directly');
});

test('craftRecipe: bails with a clear log before bot.craft() if the crafting-table approach fails', () => {
  const start = src.indexOf('export async function craftRecipe');
  const end = src.indexOf('export async function wait', start);
  const body = src.slice(start, end);
  const guardIdx = body.indexOf('if (!(await goToNearestBlock(bot, "crafting_table"');
  const craftIdx = body.indexOf('await bot.craft(');
  assert(guardIdx >= 0, 'must check the crafting-table approach result before falling through to bot.craft()');
  assert(craftIdx > guardIdx, 'the check must happen before bot.craft()');
  assert.match(body.slice(guardIdx, craftIdx), /return false;/, 'a failed approach must bail out, not just log');
});

test('smeltItem: bails before pausing "unstuck" if the furnace approach fails', () => {
  const start = src.indexOf('export async function smeltItem');
  const end = src.indexOf('export async function clearNearestFurnace', start);
  const body = src.slice(start, end);
  const guardIdx = body.indexOf('if (!(await goToNearestBlock(bot, "furnace"');
  const pauseIdx = body.indexOf('bot.modes.pause("unstuck")');
  assert(guardIdx >= 0, 'must check the furnace approach result before pausing "unstuck"');
  assert(pauseIdx > guardIdx, 'the check must happen before "unstuck" is paused');
  assert.match(body.slice(guardIdx, pauseIdx), /return false;/,
    'a failed approach must bail out before pausing "unstuck", so nothing is left paused with no resume');
});

test('viewChest: bails with a clear log before bot.openContainer() if it cannot reach the chest', () => {
  const start = src.indexOf('export async function viewChest');
  const end = src.indexOf('export async function consolidateChests', start);
  const body = src.slice(start, end);
  const guardIdx = body.indexOf('if (!(await goToPosition(bot, chest.position.x');
  const openIdx = body.indexOf('await bot.openContainer(chest)');
  assert(guardIdx >= 0, 'must check the approach result before falling through to bot.openContainer()');
  assert(openIdx > guardIdx, 'the check must happen before bot.openContainer()');
  assert.match(body.slice(guardIdx, openIdx), /return false;/, 'a failed approach must bail out, not just log');
});
