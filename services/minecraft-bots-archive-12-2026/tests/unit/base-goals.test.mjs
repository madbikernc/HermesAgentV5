// Version: 1.0.0
//
// Unit checks: base-goals.js (1.0.0), new. MINECRAFT_BOTS_RESTART_PLAN.md Phase 57 -- closes the
// shelter-building investigation's root cause (a real, tracked checklist for a persona's own
// base-infrastructure directive, role-gated via profile.json's `base_goals`).
//
// base-goals.js is safe to import directly -- no live mineflayer/network side effects at module
// scope, same precedent commands.js/decision-stall.test.mjs already established.
//
// Scope: describeBaseGoals()'s own logic (role-gating, ordering, the "Next:" line, bed-count
// deduplication against the real fleet size) with a minimal bot.findBlocks/blockAt stub that
// filters a fixed block list by the real `matching` predicate it's given -- this exercises the
// real shelter.js detection code (isBedName, bedHalves, shelterRoomsNear) rather than faking its
// output, the same precedent shelter-skills.test.mjs's own makeBot() established (an empty
// findBlocks trivially and correctly yields "no shelter yet" through the real algorithm, not a
// stub of it).
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/base-goals.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Vec3 } from 'vec3';
import { describeBaseGoals } from '../../base-goals.js';
import { BOT_ROLES } from '../../roles.js';

const fleetSize = Object.keys(BOT_ROLES).length;

const AMY_GOALS = [
  { id: 'crafting_table', label: 'a crafting table', check: 'crafting_table' },
  { id: 'furnace', label: 'a furnace', check: 'furnace' },
  { id: 'chest', label: 'at least one chest', check: 'chest' },
  { id: 'beds', label: 'a bed for every bot', check: 'beds' },
  { id: 'shelter', label: 'real shelter over all of it', check: 'shelter' },
];

function bedPair(headPos, footPos) {
  return [
    { position: headPos, name: 'red_bed', getProperties: () => ({ facing: 'north', part: 'head' }) },
    { position: footPos, name: 'red_bed', getProperties: () => ({ facing: 'north', part: 'foot' }) },
  ];
}

function makeBot({ blocks = [], home = new Vec3(0, 64, 0) } = {}) {
  return {
    spawnPoint: home,
    entity: { position: home },
    findBlocks: ({ matching, count } = {}) =>
      blocks.filter((b) => matching(b)).slice(0, count ?? blocks.length).map((b) => b.position),
    blockAt: (pos) => blocks.find((b) => b.position.x === pos.x && b.position.y === pos.y && b.position.z === pos.z) ?? null,
  };
}

test('describeBaseGoals: returns empty string when the persona has no base_goals (role-gated)', () => {
  const bot = makeBot();
  assert.equal(describeBaseGoals(bot, undefined), '');
  assert.equal(describeBaseGoals(bot, []), '');
});

test('describeBaseGoals: nothing built yet -- every item unchecked, Next names the first one', () => {
  const bot = makeBot();
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, /^BASE INFRASTRUCTURE/);
  assert.match(text, /\[ \] a crafting table/);
  assert.match(text, /\[ \] a furnace/);
  assert.match(text, /\[ \] at least one chest/);
  assert.match(text, new RegExp(`\\[ \\] a bed for every bot \\(0/${fleetSize} found nearby\\)`));
  assert.match(text, /\[ \] real shelter over all of it/);
  assert.match(text, /Next: a crafting table/);
});

test('describeBaseGoals: a crafting table nearby flips its line and advances Next to the following goal', () => {
  const bot = makeBot({ blocks: [{ position: new Vec3(2, 64, 2), name: 'crafting_table' }] });
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, /\[x\] a crafting table/);
  assert.match(text, /Next: a furnace/);
});

test('describeBaseGoals: a trapped_chest counts as "at least one chest" too', () => {
  const bot = makeBot({ blocks: [{ position: new Vec3(1, 64, 1), name: 'trapped_chest' }] });
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, /\[x\] at least one chest/);
});

test('describeBaseGoals: both halves of one placed bed count as exactly one bed, not two', () => {
  const bot = makeBot({ blocks: bedPair(new Vec3(0, 64, 0), new Vec3(0, 64, 1)) });
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, new RegExp(`\\[ \\] a bed for every bot \\(1/${fleetSize} found nearby\\)`));
});

test('describeBaseGoals: beds goal completes once distinct beds reach the real fleet size', () => {
  const blocks = [];
  for (let i = 0; i < fleetSize; i++) blocks.push(...bedPair(new Vec3(i * 3, 64, 0), new Vec3(i * 3, 64, 1)));
  const bot = makeBot({ blocks });
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, new RegExp(`\\[x\\] a bed for every bot \\(${fleetSize}/${fleetSize} found nearby\\)`));
});

test('describeBaseGoals: Next skips every satisfied earlier goal and lands on the first unmet one (shelter)', () => {
  const blocks = [
    { position: new Vec3(2, 64, 2), name: 'crafting_table' },
    { position: new Vec3(3, 64, 2), name: 'furnace' },
    { position: new Vec3(4, 64, 2), name: 'chest' },
  ];
  for (let i = 0; i < fleetSize; i++) blocks.push(...bedPair(new Vec3(i * 3, 64, 5), new Vec3(i * 3, 64, 6)));
  const bot = makeBot({ blocks });
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, /\[x\] a crafting table/);
  assert.match(text, /\[x\] a furnace/);
  assert.match(text, /\[x\] at least one chest/);
  assert.match(text, new RegExp(`\\[x\\] a bed for every bot \\(${fleetSize}/${fleetSize} found nearby\\)`));
  assert.match(text, /\[ \] real shelter over all of it/);
  assert.match(text, /Next: real shelter over all of it/);
});

test('describeBaseGoals: a bot with no spawnPoint/entity position still returns a result, never throws', () => {
  const bot = { findBlocks: () => [], blockAt: () => null };
  assert.doesNotThrow(() => describeBaseGoals(bot, AMY_GOALS));
  const text = describeBaseGoals(bot, AMY_GOALS);
  assert.match(text, /Next: a crafting table/);
});
