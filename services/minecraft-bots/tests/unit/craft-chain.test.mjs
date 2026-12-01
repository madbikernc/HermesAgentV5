// Version: 1.0.0
//
// Unit checks: skills.js's craftRecipe() sub-ingredient auto-chaining (1.12.0).
// MINECRAFT_BOTS_RESTART_PLAN.md Phase 46 -- direct operator instruction. Closes a long-flagged
// regression versus the old, archived architecture: craftRecipe() used to just report "you do
// not have the resources" and give up even when a missing ingredient was itself trivially
// craftable from what the bot already held.
//
// craftRecipe() depends on a wide surface of mc.*/world.*/bot.* APIs (mcdata.js, world.js,
// mineflayer's own bot.recipesFor()/bot.craft()) that this project's own established style
// doesn't mock -- see movement-tuning.test.mjs's own precedent for "logic too deep to mock
// without rebuilding mineflayer." These are source-scan checks on the real control-flow shape,
// confirmed against the actual function body, not a hand-mirrored reimplementation of it.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/craft-chain.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const src = (await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8')).replace(/\r\n/g, '\n');

function between(start, end) {
  const from = src.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = src.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return src.slice(from, to);
}

const fn = () => between('export async function craftRecipe', 'export async function pickupNearbyItems');

test('craftRecipe: chain depth and per-ingredient attempt caps exist and are sane', () => {
  const depthMatch = src.match(/const CRAFT_CHAIN_MAX_DEPTH = (\d+);/);
  const attemptsMatch = src.match(/const CRAFT_CHAIN_MAX_ATTEMPTS = (\d+);/);
  assert(depthMatch && Number(depthMatch[1]) > 0, 'CRAFT_CHAIN_MAX_DEPTH must exist and be positive');
  assert(attemptsMatch && Number(attemptsMatch[1]) > 0, 'CRAFT_CHAIN_MAX_ATTEMPTS must exist and be positive');
});

test('craftRecipe: takes a recursion-depth parameter, defaulted so ordinary callers never pass it', () => {
  assert.match(src, /export async function craftRecipe\(bot, itemName, num = 1, _chainDepth = 0\)/);
});

test('craftRecipe: chaining only runs below the depth cap, and only after the table-placement block has already run', () => {
  const body = fn();
  const placeTableEnd = body.indexOf('if (craftingTable) recipes = bot.recipesFor');
  const chainIdx = body.indexOf('_chainDepth < CRAFT_CHAIN_MAX_DEPTH');
  assert(placeTableEnd >= 0 && chainIdx > placeTableEnd,
    'chaining must be considered only after table-placement already ran (so "needs a table" is ruled out first)');
});

test('craftRecipe: never chains an ingredient into itself (identity guard)', () => {
  const body = fn();
  const chainIdx = body.indexOf('_chainDepth < CRAFT_CHAIN_MAX_DEPTH');
  const guardIdx = body.indexOf('ingredientName === itemName', chainIdx);
  assert(chainIdx >= 0 && guardIdx > chainIdx, 'identity guard missing or in the wrong place');
});

test('craftRecipe: refuses to chain into a raw material that has no crafting recipe at all', () => {
  const body = fn();
  assert.match(body, /getItemCraftingRecipes\(bot, ingredientName\) == null\)\s*continue;/,
    'a missing ingredient with no recipe of its own must be skipped, not chained into');
});

test('craftRecipe: recurses with an incremented depth, one run at a time, rechecking real inventory rather than precomputing a run count', () => {
  const body = fn();
  assert.match(body, /craftRecipe\(bot, ingredientName, 1, _chainDepth \+ 1\)/,
    'the recursive call must pass exactly 1 run and the incremented depth');
  const loopIdx = body.indexOf('for (let attempt = 0; attempt < CRAFT_CHAIN_MAX_ATTEMPTS');
  assert(loopIdx >= 0, 'must bound the per-ingredient retry loop with CRAFT_CHAIN_MAX_ATTEMPTS');
});

test('craftRecipe: settles briefly after an actual chain-craft, before re-fetching the recipe (live race, Phase 46)', () => {
  const body = fn();
  const chainedFlagIdx = body.indexOf('let chained = false;');
  const setTrueIdx = body.indexOf('chained = true;', chainedFlagIdx);
  const delayIdx = body.indexOf('if (chained) await new Promise', chainedFlagIdx);
  const refetchIdx = body.indexOf('recipes = craftingTable', delayIdx);
  assert(chainedFlagIdx >= 0 && setTrueIdx > chainedFlagIdx && delayIdx > setTrueIdx && refetchIdx > delayIdx,
    'must track whether a chain actually happened and settle before the retry fetch, not unconditionally');
});

test('craftRecipe: re-fetches the original recipe after chaining, before declaring failure', () => {
  const body = fn();
  const chainIdx = body.indexOf('_chainDepth < CRAFT_CHAIN_MAX_DEPTH');
  const refetchIdx = body.indexOf('bot.recipesFor(mc.getItemId(bot, itemName), null, 1, craftingTable)\n      : bot.recipesFor', chainIdx);
  const failIdx = body.indexOf('You do not have the resources to craft', chainIdx);
  assert(chainIdx >= 0 && refetchIdx > chainIdx && failIdx > refetchIdx,
    'must re-fetch recipes after attempting to chain, strictly before the final failure message');
});
