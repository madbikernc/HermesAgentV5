// Version: 1.1.0
//
// 1.1.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 43): new regression for skills.js
// 1.10.0's collectBlock() fix -- mineflayer-collectblock's own collect() rebuilds an untuned
// Movements at plugin construction and unconditionally calls setMovements() with it on every
// call, discarding collectBlock()'s own tuned instance unless it's explicitly handed to the
// plugin via bot.collectBlock.movements first.
//
// New (2026-11-28, direct report -- "look deeper. the bots are NOT moving, even when they say
// they are"): regression for pathfinding.js 1.5.0's new exported tuneMovements()/exclusionBlockIds()
// and skills.js 1.3.0's wiring of every one of its own ~18 navigation call sites through it.
// Live evidence on dgx-spark: a bare `new Movements(bot)` (skills.js's own untuned default before
// this fix) defaults to digCost=1, which exploded the pathfinder's search space against any
// non-trivial destination into 1000-2400+ visited nodes per 1000ms search, timing out without
// ever finding a route -- confirmed via `!goToCoordinates(28,70,-14,1)` producing zero net
// movement, cycling through the stuck-burst detector's 3-strikes abandon every ~12 seconds.
//
// Deliberately does NOT import tests/unit/_harness.mjs (independently broken post-Phase-5, see
// stop-cancel-only.test.mjs's own header for the confirmed ENOENT). pathfinding.js is imported
// directly -- confirmed side-effect-free at module scope (only imports vec3/swim-movements.js/
// action-vocab.js/shelter.js, no mineflayer connection). skills.js's own wiring is checked via a
// source-text scan instead of importing skills.js for real, same reason examples.test.mjs gives
// for not importing index.js: it's not index.js here, but skills.js's functions assume a live
// `bot` (pathfinder, registry, modes, ...) far beyond what's worth mocking just to prove each
// call site was wrapped.
//
// Run alone: node tests/unit/movement-tuning.test.mjs

import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { tuneMovements } from '../../pathfinding.js';

function makeFakeBot() {
  return {
    registry: {
      blocksArray: [
        { id: 1, name: 'stone', hardness: 1.5 },
        { id: 2, name: 'furnace', hardness: 3.5 }, // protected by name, not hardness
        { id: 3, name: 'obsidian', hardness: 50 }, // protected by hardness, not name
      ],
    },
  };
}

function makeFakeMovements() {
  return { blocksCantBreak: new Set(), exclusionAreasPlace: [] };
}

test('tuneMovements applies the real cost tuning (live incident history: liquid/entity/dig cost, doors)', () => {
  const tuned = tuneMovements(makeFakeBot(), makeFakeMovements());
  assert.equal(tuned.canOpenDoors, true);
  assert.equal(tuned.liquidCost, 20);
  assert.equal(tuned.entityCost, 8);
  assert.equal(tuned.digCost, 15,
    'digCost must never be left at the library default of 1 -- that is the exact bug this fix closes');
});

test('tuneMovements protects functional blocks by name and hard blocks by hardness, but not ordinary terrain', () => {
  const tuned = tuneMovements(makeFakeBot(), makeFakeMovements());
  assert.equal(tuned.blocksCantBreak.has(2), true, 'furnace: protected by name');
  assert.equal(tuned.blocksCantBreak.has(3), true, 'obsidian: protected by hardness (50 >= threshold)');
  assert.equal(tuned.blocksCantBreak.has(1), false, 'stone: ordinary terrain, must stay diggable');
});

test('tuneMovements guards scaffolding placement when exclusionAreasPlace exists, and returns the same instance', () => {
  const movements = makeFakeMovements();
  const tuned = tuneMovements(makeFakeBot(), movements);
  assert.equal(tuned, movements, 'mutates and returns the same object, never a copy');
  assert.equal(movements.exclusionAreasPlace.length, 1);

  const noHook = { blocksCantBreak: new Set() }; // no exclusionAreasPlace array at all
  assert.doesNotThrow(() => tuneMovements(makeFakeBot(), noHook));
});

test('skills.js: every navigation call site wraps its own new Movements(bot) in tuneMovements (live bug, Babs, 2026-11-28)', async () => {
  const src = (await readFile(new URL('../../skills.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');

  assert.doesNotMatch(src, /setMovements\(new Movements\(bot\)\)/,
    'an un-tuned Movements handed straight to setMovements() defaults to digCost=1 and explodes the search space');
  assert.doesNotMatch(src, /=\s*new Movements\(bot\);/,
    'an un-tuned Movements assigned straight to a local, same bug one statement earlier');

  const wrapped = src.match(/tuneMovements\(bot, new Movements\(bot\)\)/g) ?? [];
  assert(wrapped.length >= 15,
    `expected at least 15 call sites wrapped in tuneMovements(), found ${wrapped.length}`);
});

test('skills.js: collectBlock() hands its own tuned movements to the collectblock plugin before calling .collect() (live bug, Phase 43: the plugin rebuilds an untuned Movements at construction and calls setMovements() with THAT on every .collect() call, discarding all real tuning otherwise)', async () => {
  const src = (await readFile(new URL('../../skills.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');
  const start = src.indexOf('export async function collectBlock(');
  assert(start >= 0, 'collectBlock() not found');
  const end = src.indexOf('\nexport async function', start + 1);
  const body = src.slice(start, end >= 0 ? end : undefined);

  assert.match(body, /bot\.collectBlock\.movements\s*=\s*movements;/,
    'must assign the tuned movements onto bot.collectBlock.movements, the property the plugin itself reads on every .collect() call');

  const assignIdx = body.search(/bot\.collectBlock\.movements\s*=\s*movements;/);
  const collectIdx = body.indexOf('.collect(');
  assert(assignIdx >= 0 && collectIdx > assignIdx,
    'the assignment must happen before the first .collect() call, not after');
});
