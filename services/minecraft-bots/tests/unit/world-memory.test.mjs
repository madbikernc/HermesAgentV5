// Version: 1.1.1
// 1.1.1 (2026-12-02, fleet health check): every test that calls into world-memory.js reasserts
// globalThis.fetch = fakeFetch as its own first line -- see the comment beside fakeFetch for why
// (minecraft-bots-tests-fast.service's daily failure, three findNearby checks corrupted by
// world-memory-chests.test.mjs's own mock winning the race to be "whichever file touched fetch
// last" once tests/unit.test.mjs's aggregator finishes importing every file). A first attempt
// used beforeEach() instead -- wrong fix: node:test treats every dynamically-imported file's
// beforeEach as one shared global hook list, not scoped per file, so world-memory-chests.
// test.mjs's own later-registered beforeEach kept winning anyway. Reasserting inline, inside
// each test body, is the only thing actually scoped to that one test.
//
// 1.1.0 (2026-11-30): a case for isNotableDiscovery()'s new "pen" special case (world-memory.js
// 2.3.0, MINECRAFT_BOTS_RESTART_PLAN.md Phase 39).
//
// Unit checks: world-memory.js's forgetSighting()/findNearby() (2.1.0). Direct instruction,
// "fix it. they should use existing tables within a reasonable range rather than place a new
// one or waste resources creating one" -- live evidence (2026-11-29) found 6 scattered
// crafting_table sightings in the real fleet store despite craftRecipe() always picking its own
// placed table back up right after use, because nothing ever retracted a sighting once written.
//
// world-memory.js talks to hermes-memory over plain fetch() (a module-level global, not an
// injected client), so this file replaces globalThis.fetch with an in-memory fake store before
// importing it -- the same shape hermes-memory.py's own /state routes have (POST upserts by
// (agent,key), GET lists an agent's rows) -- rather than hitting the real fleet singleton from a
// unit test.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/world-memory.test.mjs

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
// that import pass (here, world-memory-chests.test.mjs, imported right after this file) wins for
// every test that runs afterward, this file's own included, no matter which `store` its own
// closures still reference. Every test below that touches world-memory.js reassigns
// globalThis.fetch = fakeFetch as its own first line, so it can never be left pointing at a
// sibling file's store by the time it runs.
globalThis.fetch = fakeFetch;

const worldMemory = await import('../../world-memory.js');

test('isNotableDiscovery: a crafting table is notable, plain terrain is not', () => {
  assert.equal(worldMemory.isNotableDiscovery('crafting_table'), true);
  assert.equal(worldMemory.isNotableDiscovery('dirt'), false);
});

test('isNotableDiscovery: a pen is notable too, the same special case as *_bed', () => {
  assert.equal(worldMemory.isNotableDiscovery('pen'), true);
});

test('recordSightingIfNotable: a non-notable block is never written', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  await worldMemory.recordSightingIfNotable('dirt', { x: 1, y: 2, z: 3 });
  assert.equal(store.size, 0);
});

test('forgetSighting: tombstones the exact key recordSightingIfNotable wrote, so it stops reading as known', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  const pos = { x: 39, y: 91, z: 1 };
  await worldMemory.recordSightingIfNotable('crafting_table', pos);
  assert.deepEqual(
    (await worldMemory.getKnownSightings('crafting_table')).map((s) => [s.x, s.y, s.z]),
    [[39, 91, 1]],
    'the sighting is known before it is forgotten'
  );
  await worldMemory.forgetSighting('crafting_table', pos);
  assert.deepEqual(
    await worldMemory.getKnownSightings('crafting_table'), [],
    'a forgotten sighting must not still read as known -- this is the exact ghost-entry bug: 6 ' +
    'crafting_table rows survived live despite every one of them already having been picked back up'
  );
});

test('forgetSighting: a non-notable name is a no-op, same guard recordSightingIfNotable uses', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  await worldMemory.forgetSighting('dirt', { x: 1, y: 2, z: 3 });
  assert.equal(store.size, 0);
});

test('findNearby: returns the known sighting within maxDistance', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  await worldMemory.recordSightingIfNotable('crafting_table', { x: 0, y: 64, z: 0 });
  const found = await worldMemory.findNearby('crafting_table', { x: 10, y: 64, z: 0 }, 48);
  assert(found, 'a sighting 10 blocks away is within a 48-block search range');
  assert.equal(found.x, 0);
});

test('findNearby: returns null when the closest known sighting is further than maxDistance', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  await worldMemory.recordSightingIfNotable('crafting_table', { x: 100, y: 64, z: 0 });
  const found = await worldMemory.findNearby('crafting_table', { x: 0, y: 64, z: 0 }, 48);
  assert.equal(found, null, 'a known table 100 blocks away is not "nearby" at a 48-block cutoff');
});

test('findNearby: returns null when nothing is known at all', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  const found = await worldMemory.findNearby('crafting_table', { x: 0, y: 64, z: 0 }, 48);
  assert.equal(found, null);
});

test('findNearby: a forgotten sighting is never returned, even when it would have been the closest', async () => {
  globalThis.fetch = fakeFetch; store.clear();
  const forgotten = { x: 5, y: 64, z: 5 };
  await worldMemory.recordSightingIfNotable('crafting_table', forgotten);
  await worldMemory.forgetSighting('crafting_table', forgotten);
  await worldMemory.recordSightingIfNotable('crafting_table', { x: 30, y: 64, z: 0 });
  const found = await worldMemory.findNearby('crafting_table', { x: 0, y: 64, z: 0 }, 48);
  assert.equal(found.x, 30, 'the forgotten, closer one is skipped in favor of the real remaining one');
});
