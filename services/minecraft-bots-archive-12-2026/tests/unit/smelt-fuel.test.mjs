// Version: 1.0.0
//
// Unit checks: skills.js's smeltItem() (1.7.0). MINECRAFT_BOTS_RESTART_PLAN.md Phase 31 --
// researching the iron-pickaxe curriculum stage found two real, live bugs: putFuel() had no error
// handling (a rejected/full fuel slot aborted the whole smelt even with enough fuel already on
// hand), and every exit path collected a furnace this call had just placed, the same
// "immediately picks the utility block back up" anti-pattern 1.5.0 already fixed for crafting
// tables. skills.js is safely importable directly (go-to-surface.test.mjs's own header has the
// confirmation this project relies on).
//
// The behavioral test below gives smeltItem an already-nearby furnace (bot.findBlocks returns it
// immediately) specifically to skip the deeper world-memory/placement branches, which this file
// instead verifies by reading the real source -- faithfully mocking worldMemory's network call and
// placeBlock's own block-placement machinery would mean rebuilding both, for no more confidence
// than reading the two real lines does.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/smelt-fuel.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { smeltItem } from '../../skills.js';

const src = await readFile(fileURLToPath(new URL('../../skills.js', import.meta.url)), 'utf8');

function makeFurnace() {
  const calls = { putFuel: 0, putInput: 0 };
  return {
    calls,
    inputItem() { return null; },
    fuelItem() { return null; },
    outputItem() { return true; },
    async putFuel() {
      calls.putFuel++;
      throw new Error('Unable to deposit item into this container slot');
    },
    async putInput() { calls.putInput++; },
    async takeOutput() { return { type: 1, count: 1 }; },
    async takeInput() {},
    async takeFuel() {},
  };
}

function makeBot() {
  const furnacePos = { x: 0, y: 64, z: 0, distanceTo() { return 0; } };
  const furnace = makeFurnace();
  const slots = new Array(46).fill(null);
  slots[9] = { name: 'raw_iron', count: 1 };
  slots[10] = { name: 'coal', count: 5 };
  return {
    version: '1.21.1',
    output: '',
    interrupt_code: false,
    game: { gameMode: 'survival' },
    modes: { pause() {}, isOn() { return false; } },
    inventory: { items: () => [{ name: 'raw_iron', count: 1 }, { name: 'coal', count: 5 }], slots },
    entity: { position: furnacePos },
    findBlocks() { return [furnacePos]; },
    blockAt(pos) { return { name: 'furnace', position: pos }; },
    async lookAt() {},
    async openFurnace() { return furnace; },
    async closeWindow() {},
    __furnace: furnace,
  };
}

test('smeltItem: a rejected putFuel (full or invalid slot) does not abort a smelt that already has enough fuel items on hand', async () => {
  const bot = makeBot();
  const ok = await smeltItem(bot, 'raw_iron', 1);
  assert.match(bot.output, /could not add fuel/i, 'must log the fuel-add failure instead of silently swallowing it');
  assert.doesNotMatch(bot.output, /there is no furnace nearby/i);
  assert.equal(bot.__furnace.calls.putInput, 1, 'must proceed to putInput despite the fuel exception, not abort before it');
  assert.equal(ok, true, 'the smelt itself must still complete successfully');
});

test('smeltItem: no longer collects a furnace it placed -- the same anti-pattern 1.5.0 already fixed for crafting tables', () => {
  const body = between(src, 'export async function smeltItem', 'export async function clearNearestFurnace');
  assert.doesNotMatch(body, /collectBlock\(/, 'must never pick the furnace back up after smelting');
});

test('smeltItem: checks world-memory for a known furnace before placing a new one', () => {
  const body = between(src, 'export async function smeltItem', 'export async function clearNearestFurnace');
  const findNearbyIdx = body.indexOf('worldMemory.findNearby');
  const placeIdx = body.indexOf('await placeBlock(bot, "furnace"');
  assert(findNearbyIdx >= 0 && placeIdx > findNearbyIdx, 'must look for a known furnace before placing a new one');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = source.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
