// Version: 1.0.0
//
// Unit checks: progression-skills.js (1.0.0), new. MINECRAFT_BOTS_RESTART_PLAN.md Phases 29-33 --
// one orchestrating skill per pickaxe-tier curriculum stage. progression-skills.js is safely
// importable directly the same way skills.js already is (go-to-surface.test.mjs's own header has
// the confirmation this project relies on).
//
// Scope: these orchestrators call deep into real mineflayer machinery (pathfinder, bot.craft,
// bot.dig, the furnace window, ...) once past their own guard clauses -- faithfully mocking all of
// that would mean rebuilding mineflayer, so this file checks what's actually checkable without it:
// each function's own real-state guard clauses (computed purely from curriculum.js's
// highestPickaxeTier()/real inventory counts, no network involved), and the two pure helper
// functions exported for direct testing (branchDirection, hasAdjacentHazard). The deeper
// sequencing inside each function is read-verified against the real source, same as this
// project's own precedent for logic too deep to mock (decision-stall.test.mjs's between()).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/progression-skills.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import {
  bootstrapTools, upgradeToIron, stripMine, buildNetherPortal, mineAncientDebris,
  branchDirection, hasAdjacentHazard,
} from '../../progression-skills.js';

const src = await readFile(fileURLToPath(new URL('../../progression-skills.js', import.meta.url)), 'utf8');

function v3(x, y, z) {
  return { x, y, z, offset(dx, dy, dz) { return v3(x + dx, y + dy, z + dz); }, clone() { return v3(x, y, z); } };
}

function makeBot({ itemCounts = {}, y = 64, yaw = 0 } = {}) {
  const slots = new Array(46).fill(null);
  const itemsList = [];
  let i = 9;
  for (const [name, count] of Object.entries(itemCounts)) {
    const item = { name, count };
    slots[i++] = item;
    itemsList.push(item);
  }
  return {
    version: '1.21.1',
    output: '',
    interrupt_code: false,
    inventory: { items: () => itemsList, slots },
    heldItem: null,
    entity: { position: v3(0, y, 0), yaw },
    blockAt() { return { name: 'stone' }; },
  };
}

// --- Guard clauses -------------------------------------------------------------------------------

test('bootstrapTools: already holding any pickaxe is a clean no-op, not a wasted attempt', async () => {
  const bot = makeBot({ itemCounts: { wooden_pickaxe: 1 } });
  assert.equal(await bootstrapTools(bot), false);
  assert.match(bot.output, /already have a pickaxe/i);
});

test('upgradeToIron: already at iron tier or better is a clean no-op', async () => {
  const bot = makeBot({ itemCounts: { iron_pickaxe: 1 } });
  assert.equal(await upgradeToIron(bot), false);
  assert.match(bot.output, /already have an iron pickaxe/i);
});

test('upgradeToIron: refuses outright with no pickaxe at all, instead of attempting stone-tier work', async () => {
  const bot = makeBot({});
  assert.equal(await upgradeToIron(bot), false);
  assert.match(bot.output, /needs at least a wooden pickaxe/i);
});

test('stripMine: refuses without a stone pickaxe instead of attempting to descend', async () => {
  const bot = makeBot({ itemCounts: { wooden_pickaxe: 1 } });
  assert.equal(await stripMine(bot), false);
  assert.match(bot.output, /needs at least a stone pickaxe/i);
});

test('buildNetherPortal: refuses without a diamond pickaxe instead of attempting to mine obsidian', async () => {
  const bot = makeBot({ itemCounts: { iron_pickaxe: 1 } });
  assert.equal(await buildNetherPortal(bot), false);
  assert.match(bot.output, /needs a diamond pickaxe/i);
});

test('mineAncientDebris: refuses without a diamond pickaxe instead of attempting to dig', async () => {
  const bot = makeBot({ itemCounts: { iron_pickaxe: 1 }, y: 15 });
  assert.equal(await mineAncientDebris(bot), false);
  assert.match(bot.output, /needs a diamond pickaxe/i);
});

test('mineAncientDebris: refuses outside the real 8-22 ancient-debris band, even with the right tool', async () => {
  const bot = makeBot({ itemCounts: { diamond_pickaxe: 1 }, y: 64 });
  assert.equal(await mineAncientDebris(bot), false);
  assert.match(bot.output, /outside the real 8-22/i);
});

// --- Pure helpers ----------------------------------------------------------------------------------

test('branchDirection: yaw 0 snaps onto the z axis, never a diagonal', () => {
  const dir = branchDirection({ entity: { yaw: 0 } });
  assert.equal(dir.x, 0);
  assert.equal(Math.abs(dir.z), 1);
});

test('branchDirection: a quarter-turn snaps onto the x axis instead', () => {
  const dir = branchDirection({ entity: { yaw: Math.PI / 2 } });
  assert.equal(dir.z, 0);
  assert.equal(Math.abs(dir.x), 1);
});

test('hasAdjacentHazard: lava directly beside the target position is detected', () => {
  const bot = { blockAt(pos) { return pos.x === 1 ? { name: 'lava' } : { name: 'stone' }; } };
  assert.equal(hasAdjacentHazard(bot, v3(0, 10, 0)), true);
});

test('hasAdjacentHazard: an ordinary stone neighborhood is not flagged', () => {
  const bot = { blockAt() { return { name: 'stone' }; } };
  assert.equal(hasAdjacentHazard(bot, v3(0, 10, 0)), false);
});

// --- Sequencing, read-verified against the real source (too deep to faithfully mock) --------------

test('stripMine: checks the real descended y against the target before ever branch-mining', () => {
  const body = between(src, 'export async function stripMine', 'export async function buildNetherPortal');
  const descendIdx = body.indexOf('skills.digDown');
  const checkIdx = body.indexOf('Math.abs(actualY - targetY)');
  const branchIdx = body.indexOf('for (let i = 1; i <= branchLength');
  assert(descendIdx >= 0 && checkIdx > descendIdx && branchIdx > checkIdx,
    'must descend, then verify real position, then branch-mine -- in that order');
});

test('mineAncientDebris: checks for an adjacent hazard before breaking each block, not after', () => {
  const body = between(src, 'export async function mineAncientDebris', undefined);
  const hazardIdx = body.indexOf('hasAdjacentHazard(bot, pos)');
  const breakIdx = body.indexOf('skills.breakBlockAt(bot, pos.x, pos.y, pos.z)');
  assert(hazardIdx >= 0 && breakIdx > hazardIdx, 'the hazard check must come before the first break in the loop');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = end ? source.indexOf(end, from + start.length) : source.length;
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
