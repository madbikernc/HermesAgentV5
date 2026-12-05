// Version: 1.0.1
// 1.0.1 (2026-12-02, fleet health check): every test that calls into world-memory.js reasserts
// globalThis.fetch = fakeFetch as its own first line, the same fix world-memory.test.mjs needed
// -- see the comment beside fakeFetch here for why (a first attempt using beforeEach() was the
// wrong fix: node:test shares one global hook list across every dynamically-imported file, not
// one scoped per file, so whichever file's beforeEach was registered last would have kept
// winning anyway).
//
// Unit checks: world-memory.js's chest-content memory (2.2.0) -- itemFamily()/rankStoreChests()/
// findConsolidation()/recordChestSnapshot()/getKnownChests(). Direct instruction, "look in the
// archive for the chest use/re-use/consolidation fixes. examine them and bring them forward".
//
// The rankStoreChests()/findConsolidation() worked examples below are the SAME fixture positions
// and contents the archived fleet's own tests used (services/minecraft-bots/tests/unit/
// chests-2.test.mjs's "Chests: an item is stored with its own kind before the nearest empty
// chest" / "...a split kind is moved from the smaller pile to the larger" checks, against the
// pre-port actions.js via tests/unit/_harness.mjs's vm-sliced chestMemory()/chestAt()) -- reused
// here directly against the real ported functions, so a passing test here is proof the port kept
// the exact same tiering/selection behavior, not just "some ranking exists."
//
// world-memory.js talks to hermes-memory over plain fetch() (a module-level global, not an
// injected client), so this file replaces globalThis.fetch with an in-memory fake store before
// importing it, the same shape hermes-memory.py's own /state routes have.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/world-memory-chests.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';

const store = new Map(); // "agent\u0000key" -> value

const fakeFetch = async (url, opts = {}) => {
  const u = new URL(url);
  if ((opts.method || 'GET') === 'POST' && u.pathname === '/state') {
    const { agent, key, value } = JSON.parse(opts.body);
    store.set(`${agent}\u0000${key}`, value);
    return { ok: true, json: async () => ({}) };
  }
  if (u.pathname.startsWith('/state/')) {
    const agent = u.pathname.slice('/state/'.length);
    const state = [...store.entries()]
      .filter(([k]) => k.startsWith(`${agent}\u0000`))
      .map(([k, value]) => ({ key: k.slice(agent.length + 1), value, updated_at: 0 }));
    return { ok: true, json: async () => ({ state }) };
  }
  return { ok: false, status: 404, json: async () => ({ error: 'no such route' }) };
};
// tests/unit.test.mjs's aggregator imports ~40 files in one process before node:test actually
// runs any of their deferred test bodies -- whichever file assigns globalThis.fetch LAST during
// that import pass wins for every test that runs afterward, not just its own. Every test below
// that touches world-memory.js reassigns globalThis.fetch = fakeFetch as its own first line, so
// it can never be left pointing at a sibling file's store by the time it runs.
globalThis.fetch = fakeFetch;

const worldMemory = await import('../../world-memory.js');

// Mirrors the archive's own chestAt(x, contents, extra) test fixture helper: every chest sits at
// (x, 64, 0).
function chestAt(x, contents, extra = {}) {
  return { x, y: 64, z: 0, contents, ...extra };
}

test('itemFamily: the same groupings the archive used', () => {
  assert.equal(worldMemory.itemFamily('spruce_wood'), 'log');
  assert.equal(worldMemory.itemFamily('red_wool'), 'wool');
  assert.equal(worldMemory.itemFamily('cobbled_deepslate'), 'stone');
  assert.equal(worldMemory.itemFamily('raw_iron'), 'ore');
  assert.equal(worldMemory.itemFamily('beef'), 'food');
  assert.equal(worldMemory.itemFamily('stone_pickaxe'), 'tools');
});

test('rankStoreChests: an item is stored with its own kind before the nearest empty chest', () => {
  const known = [
    chestAt(2, {}),
    chestAt(4, { white_wool: 5 }),
    chestAt(8, { oak_log: 12 }),
    chestAt(10, { birch_log: 64 }, { freeSlots: 0 }),
    chestAt(12, { birch_log: 3 }),
    chestAt(100, { birch_log: 30 }),
    chestAt(200, { birch_log: 30 }), // 200 blocks off (0,64,0) -- outside the 128-block maxDistance below
  ];
  const seen = [{ x: 2, y: 64, z: 0 }, { x: 3, y: 64, z: 0 }, { x: 4, y: 64, z: 0 }]; // (3,64,0) never snapshotted
  const ranked = worldMemory.rankStoreChests(known, seen, 'birch_log', { x: 0, y: 64, z: 0 }, 128);
  assert.deepEqual(ranked.map((r) => r.position.x), [12, 100, 8, 2, 3, 4, 10],
    'same item (100 blocks off still counts), then same family, then empty/unknown, then other things, a full chest last, 200 off not at all');
});

test('rankStoreChests: a live-seen position already known is enriched with its own contents, not treated as unknown', () => {
  const known = [chestAt(5, { diamond: 2 })];
  const ranked = worldMemory.rankStoreChests(known, [{ x: 5, y: 64, z: 0 }], 'diamond', { x: 0, y: 64, z: 0 }, 128);
  assert.equal(ranked[0].tier, 0, 'the live-seen chest at the exact known position must rank as an exact match, not unknown');
});

test('findConsolidation: a split kind is moved from the smaller pile to the larger, not into a full chest', () => {
  const known = [
    chestAt(0, { oak_log: 10, bread: 4 }),
    chestAt(5, { birch_log: 70, cobblestone: 64 }, { freeSlots: 5 }),
    chestAt(9, { bread: 30 }, { freeSlots: 0 }),
    chestAt(200, { oak_log: 500 }), // outside the 128-block maxDistance below
  ];
  const plan = worldMemory.findConsolidation(known, { x: 0, y: 64, z: 0 }, 128);
  assert.equal(plan.family, 'log');
  assert.equal(plan.from.position.x, 0);
  assert.equal(plan.to.position.x, 5);
  assert.deepEqual({ ...plan.from.items }, { oak_log: 10 });

  assert.equal(
    worldMemory.findConsolidation(known, { x: 0, y: 64, z: 0 }, 128, { involving: '9,64,0' }), null,
    'the bread chest is full, so there is nothing to bring into it'
  );
  const onlyOneFamilyEach = [chestAt(0, { oak_log: 1 }), chestAt(3, { white_wool: 1 })];
  assert.equal(worldMemory.findConsolidation(onlyOneFamilyEach, { x: 0, y: 64, z: 0 }, 128), null,
    'no family is split across two chests here -- nothing to consolidate');
});

test('recordChestSnapshot + getKnownChests: a snapshot is readable back, under its own namespace', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  await worldMemory.recordChestSnapshot({ x: 1, y: 64, z: 1 },
    [{ name: 'oak_log', count: 3 }, { name: 'oak_log', count: 2 }, { name: 'bread', count: 1 }], 27);
  const known = await worldMemory.getKnownChests();
  assert.equal(known.length, 1);
  assert.deepEqual(known[0].contents, { oak_log: 5, bread: 1 }, 'same-name items across slots are summed');
  assert.equal(known[0].freeSlots, 24, 'slotCount minus how many item stacks were actually in it');
});

test('recordChestSnapshot: an incidental plain sighting of the same chest can never clobber its real contents snapshot', async () => {
  // The exact ghost-entry-shaped bug class world-memory.js 2.1.0 fixed for crafting tables, in
  // reverse: here the risk is a generic recordSightingIfNotable() (fired by ANY plain findBlocks
  // scan that happens to pass this chest) overwriting a deliberately-taken contents snapshot with
  // a bare position-only value. Kept apart by construction -- "chest_contents:" is never
  // "chest:" -- this proves it, not just asserts the two constants differ.
  globalThis.fetch = fakeFetch; store.clear();
  const pos = { x: 7, y: 64, z: 7 };
  await worldMemory.recordChestSnapshot(pos, [{ name: 'iron_ingot', count: 9 }], 27);
  await worldMemory.recordSightingIfNotable('chest', pos);
  const known = await worldMemory.getKnownChests();
  assert.equal(known.length, 1);
  assert.deepEqual(known[0].contents, { iron_ingot: 9 }, 'the contents snapshot must survive an incidental plain sighting of the same chest');
});

test('chestKey: the same key recordChestSnapshot itself files a chest under', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  const pos = { x: 3, y: 64, z: 9 };
  await worldMemory.recordChestSnapshot(pos, [{ name: 'coal', count: 4 }], 27);
  const plan = worldMemory.findConsolidation(
    [{ x: 3, y: 64, z: 9, contents: { coal: 4 }, freeSlots: 26 }, { x: 10, y: 64, z: 9, contents: { coal: 50 }, freeSlots: 10 }],
    { x: 3, y: 64, z: 9 }, 128, { involving: worldMemory.chestKey(pos) }
  );
  assert(plan, 'the plan must be found when involving is keyed the same way recordChestSnapshot itself writes under');
});
