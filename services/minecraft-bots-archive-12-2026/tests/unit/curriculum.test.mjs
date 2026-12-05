// Version: 1.1.0
//
// 1.1.0 (2026-11-29, MINECRAFT_BOTS_RESTART_PLAN.md Phase 30): new diagnoseStall() checks. curriculum.js
// now imports mcdata.js/world.js (real npm deps: minecraft-data/prismarine-item via mcdata.js) --
// safely importable directly here the same way go-to-surface.test.mjs's own header already
// confirmed for skills.js (no live/network side effects at module scope). makeInventoryBot() below
// provides a real `inventory.slots` array (not the bracket-indexed object makeBot() above uses),
// because world.getInventoryCounts() iterates it with a real `for...of`, not bracket access.
//
// 1.0.0
//
// Unit checks: curriculum.js (1.0.0), new. The survival-gear progression curriculum --
// MINECRAFT_BOTS_RESTART_PLAN.md Phase 28 -- walks a bot's real inventory/equipped slots to find
// her next pickaxe-tier milestone, so the system prompt can hand the model a concrete, verified
// "what's next and how" instead of a bare "what will you do next?" (the gap behind Phase 20's
// cobblestone-before-pickaxe dead loop).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/curriculum.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { highestPickaxeTier, currentStage, describeProgression, diagnoseStall } from '../../curriculum.js';

function makeBot({ items = [], slots = {}, heldItem = null } = {}) {
  return {
    inventory: { items: () => items, slots },
    heldItem,
  };
}

function makeInventoryBot(itemCounts = {}) {
  const slots = new Array(46).fill(null);
  const itemsList = [];
  let i = 9;
  for (const [name, count] of Object.entries(itemCounts)) {
    const item = { name, count };
    slots[i++] = item;
    itemsList.push(item);
  }
  return { version: '1.21.1', inventory: { items: () => itemsList, slots } };
}

test('curriculum: empty inventory targets the wooden-tier goal', () => {
  const bot = makeBot({});
  assert.equal(highestPickaxeTier(bot), -1);
  const stage = currentStage(bot);
  assert.equal(stage.complete, false);
  assert.equal(stage.tier, 'wooden');
  assert.match(stage.goal, /wooden tools/i);
});

test('curriculum: a wooden pickaxe in bulk inventory targets stone', () => {
  const bot = makeBot({ items: [{ name: 'wooden_pickaxe', count: 1 }] });
  assert.equal(currentStage(bot).tier, 'stone');
});

test('curriculum: a stone pickaxe targets iron', () => {
  const bot = makeBot({ items: [{ name: 'stone_pickaxe', count: 1 }] });
  assert.equal(currentStage(bot).tier, 'iron');
});

test('curriculum: an iron pickaxe equipped in an armor/offhand slot (not bulk inventory) targets diamond', () => {
  const bot = makeBot({ slots: { 45: { name: 'iron_pickaxe', count: 1 } } });
  assert.equal(currentStage(bot).tier, 'diamond');
});

test('curriculum: a diamond pickaxe as the held item targets netherite', () => {
  const bot = makeBot({ heldItem: { name: 'diamond_pickaxe', count: 1 } });
  assert.equal(currentStage(bot).tier, 'netherite');
});

test('curriculum: a netherite pickaxe reports completion with a real message, not a missing stage', () => {
  const bot = makeBot({ items: [{ name: 'netherite_pickaxe', count: 1 }] });
  const stage = currentStage(bot);
  assert.equal(stage.complete, true);
  assert.ok(stage.message && stage.message.length > 0, 'completion must carry real text, not be silently empty');
});

test('curriculum: a golden pickaxe is never read as a mining-tier upgrade', () => {
  const woodenOnly = makeBot({ items: [{ name: 'wooden_pickaxe', count: 1 }] });
  const woodenPlusGolden = makeBot({
    items: [{ name: 'wooden_pickaxe', count: 1 }, { name: 'golden_pickaxe', count: 1 }],
  });
  assert.equal(highestPickaxeTier(woodenOnly), highestPickaxeTier(woodenPlusGolden),
    'golden must not outrank wooden -- it is deliberately excluded from MINING_TIERS');
  assert.equal(currentStage(woodenPlusGolden).tier, 'stone');
});

test('curriculum: describeProgression renders both the goal and the hint for a non-complete stage', () => {
  const bot = makeBot({});
  const text = describeProgression(bot);
  assert.match(text, /PROGRESSION/);
  assert.match(text, /wooden tools/i);
  assert.match(text, /crafting table/i);
});

test('diagnoseStall: the exact Phase 19 dead loop -- collectBlocks(cobblestone) with no pickaxe at all -- names the missing tool', () => {
  const bot = makeInventoryBot({});
  const diagnosis = diagnoseStall(bot, '!collectBlocks', ['cobblestone', 3]);
  assert.ok(diagnosis, 'must return a concrete diagnosis for the documented Phase 19 case, not null');
  assert.match(diagnosis, /pickaxe/i, 'must name the real missing tool kind');
});

test('diagnoseStall: collectBlocks when the bot already holds a valid tool returns null', () => {
  const bot = makeInventoryBot({ wooden_pickaxe: 1 });
  assert.equal(diagnoseStall(bot, '!collectBlocks', ['cobblestone', 3]), null);
});

test('diagnoseStall: craftRecipe with a genuinely missing ingredient names it from real recipe data', () => {
  const bot = makeInventoryBot({});
  const diagnosis = diagnoseStall(bot, '!craftRecipe', ['stone_pickaxe', 1]);
  assert.ok(diagnosis, 'must return a concrete diagnosis, not null, when ingredients are genuinely missing');
  assert.match(diagnosis, /cobblestone/i, 'must name the real missing ingredient from live recipe data, not a hand-typed guess');
});

test('diagnoseStall: craftRecipe with every ingredient already on hand returns null', () => {
  const bot = makeInventoryBot({ cobblestone: 10, stick: 10 });
  assert.equal(diagnoseStall(bot, '!craftRecipe', ['stone_pickaxe', 1]), null);
});

test('diagnoseStall: a command it has no diagnosis logic for returns null, not a crash', () => {
  const bot = makeInventoryBot({});
  assert.doesNotThrow(() => diagnoseStall(bot, '!goToSurface', []));
  assert.equal(diagnoseStall(bot, '!goToSurface', []), null);
});
