// Version: 1.2.0
//
// 1.2.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 50, direct operator question "why are
// they not fleeing or fighting?"): regression checks for skills.js 1.12.2's self_defense/cowardice
// permanent-pause fix. makeBot() now carries a bot.modes mock that mirrors index.js's own real
// pause()/unpause()/isOn() shim exactly (the `_savedOn` save-once/restore-once semantics), rather
// than a bare spy -- the bug was specifically that pause() without a matching unpause() leaves a
// mode stuck off, so the test needs the real restore logic to catch a missing unpause, not just a
// call-count check that a looser spy could pass by accident.
//
// 1.1.0 (2026-11-30): rewritten for skills.js 1.9.1's corrected fix. The first fix (1.7.1) checked
// bot.entities[entity.id] to tell a kill from a flee -- wrong, found by actually RUNNING the live
// scenario, not just reading the code: mineflayer drops an entity from bot.entities once it's out
// of tracking range, same as on death, so a tanky test husk teleported 600 blocks away still read
// as a false kill. Now mocks mineflayer's own "entityDead" event instead, the real signal.
//
// Unit checks: skills.js's attackEntity() (1.9.1). MINECRAFT_BOTS_RESTART_PLAN.md Phase 35 -- found
// porting tests/live.test.mjs's own "lost track" scenario that the live kill loop exits identically
// whether the target died or just fled past the 24-block radius, logging "Successfully killed"
// either way. skills.js is safely importable directly (go-to-surface.test.mjs's own header has the
// confirmation this project relies on). A new file rather than the pre-existing combat.test.mjs:
// that one runs through tests/unit/_harness.mjs against the archived actions.js/index.js source via
// a VM sandbox, already broken (ENOENT on action-search.js, documented in Phases 18/22) and
// unrelated to the live skills.js this fix touches.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/combat-skills.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { attackEntity, attackNearest, defendSelf, goToPlayer } from '../../skills.js';

function v3(x, y, z) {
  return { x, y, z, distanceTo(o) { return Math.hypot(x - o.x, y - o.y, z - o.z); } };
}

// Mirrors index.js's own bot.modes shim exactly (save-once/restore-once via `_savedOn`) -- a
// looser pause/unpause call-count spy would not catch the real bug (a pause with no matching
// unpause leaves the mode stuck off), only this real restore semantics does.
function makeModes(initial) {
  const state = {};
  for (const [name, on] of Object.entries(initial)) state[name] = { on };
  return {
    pause(name) {
      const m = state[name];
      if (m && m._savedOn === undefined) { m._savedOn = m.on; m.on = false; }
    },
    unpause(name) {
      const m = state[name];
      if (m && m._savedOn !== undefined) { m.on = m._savedOn; m._savedOn = undefined; }
    },
    isOn(name) { return !!state[name]?.on; },
  };
}

function makeBot() {
  const bot = new EventEmitter();
  bot.calls = { attack: 0, stop: 0 };
  bot.output = '';
  bot.interrupt_code = false;
  bot.entities = {};
  bot.entity = { position: v3(0, 64, 0) };
  bot.inventory = { items: () => [] };
  bot.pvp = { attack() { bot.calls.attack++; }, stop() { bot.calls.stop++; } };
  bot.nearestEntity = () => null;
  bot.players = {};
  bot.modes = makeModes({ self_defense: true, cowardice: false, self_preservation: true, cheat: false });
  return bot;
}

test('attackEntity: a real "entityDead" event while still in range is a kill', async () => {
  const bot = makeBot();
  const target = { id: 1, name: 'husk', position: v3(1, 64, 0) };
  bot.entities[1] = target; // stays in range the whole time
  const pending = attackEntity(bot, target);
  await new Promise((r) => setTimeout(r, 100));
  bot.emit('entityDead', target);
  const result = await pending;
  assert.equal(result, true);
  assert.match(bot.output, /Successfully killed husk/);
});

test('attackEntity: leaving range with no "entityDead" event is lost track, not a kill (the live-found bug)', async () => {
  const bot = makeBot();
  // Not added to bot.entities at all -- matches the live bug exactly: mineflayer drops an entity
  // from bot.entities once it's out of tracking range, the same way it would on death. entityDead
  // (never emitted here) is the only thing that must tell the two apart.
  const farTarget = { id: 1, name: 'husk', position: v3(100, 64, 0) };
  const result = await attackEntity(bot, farTarget);
  assert.equal(result, false);
  assert.match(bot.output, /Lost track of husk/);
  assert.doesNotMatch(bot.output, /Successfully killed/);
  assert.equal(bot.calls.stop, 1, 'must stop the attack once she gives up on a fled target');
});

test('attackNearest: cowardice is restored after the call even when no mob of that type is found (live bug: permanently stuck paused)', async () => {
  const bot = makeBot();
  // cowardice starts ON here (unlike makeBot()'s default) so the pause actually produces a
  // visible false -> true round trip to assert on -- against makeBot()'s default (already off),
  // a pause-with-no-unpause bug is invisible since the value never changes.
  bot.modes = makeModes({ cowardice: true, self_preservation: true });
  const result = await attackNearest(bot, 'zombie');
  assert.equal(result, false);
  assert.equal(bot.modes.isOn('cowardice'), true, 'cowardice must come back to its pre-call state (on), not stay force-paused forever');
  assert.equal(bot.modes.isOn('self_preservation'), true, 'unconditionally unpausing self_preservation must be a safe no-op when it was never paused');
});

test('defendSelf: self_defense and cowardice are restored after the call even with no enemy nearby (live bug: permanently stuck paused)', async () => {
  const bot = makeBot();
  const result = await defendSelf(bot);
  assert.equal(result, false);
  assert.equal(bot.modes.isOn('self_defense'), true, 'self_defense must come back on, not stay force-paused forever');
  assert.equal(bot.modes.isOn('cowardice'), false, 'cowardice must come back to its pre-call state (off)');
});

test('goToPlayer: self_defense and cowardice are restored after the call even when the player cannot be found (live bug: permanently stuck paused)', async () => {
  const bot = makeBot();
  const result = await goToPlayer(bot, 'Nobody');
  assert.equal(result, false);
  assert.match(bot.output, /Could not find Nobody/);
  assert.equal(bot.modes.isOn('self_defense'), true, 'self_defense must come back on, not stay force-paused forever');
  assert.equal(bot.modes.isOn('cowardice'), false, 'cowardice must come back to its pre-call state (off)');
});
