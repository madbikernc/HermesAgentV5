// Version: 1.0.0
//
// Unit checks: skills.js's goToSurface() (1.4.0). Direct instruction following "evaluate their
// actions for useful progress" -- a fresh live journal pull (2026-11-29) showed both bots frozen
// in place for 150-245 decision ticks straight, each tick calling !goToSurface() and getting back
// "You have reached..."/"Going to the surface at y=Y" even though neither bot moved at all: they
// were already standing on the topmost block of their own column, which IS this function's own
// target, so goToPosition trivially "succeeded" without any real travel. goToSurface() now checks
// for that case up front and reports it as a distinct, non-success outcome instead of calling
// goToPosition at all.
//
// skills.js is safely importable directly -- the legacy-baseline tests (beds/combat/crafting/
// farming/shelter) already do this, confirmed no live side effects at module scope.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/go-to-surface.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { goToSurface } from '../../skills.js';

function makeBot({ x, y, z, surfaceBlockY }) {
  return {
    entity: { position: { x, y, z } },
    modes: { isOn: () => false },
    targetDigBlock: undefined,
    output: '',
    blockAt(v) {
      if (v.y === surfaceBlockY) return { name: 'stone', position: { x: v.x, y: v.y, z: v.z } };
      return null;
    },
  };
}

test('goToSurface: already standing on the topmost block reports a distinct non-success, never calls goToPosition', async () => {
  // Bot at y=94, solid ground at y=93 -- the surface target (93+1=94) IS the bot's current position.
  const bot = makeBot({ x: 10, y: 94, z: 5, surfaceBlockY: 93 });
  const result = await goToSurface(bot);
  assert.equal(result, false, 'a no-op must not report success');
  assert.match(bot.output, /already at the surface/i, 'must tell the model distinctly that nothing happened');
  assert.doesNotMatch(bot.output, /you have reached/i, 'must never claim arrival when it never traveled');
});

test('goToSurface: genuinely below the surface still attempts real travel, not the short-circuit', async () => {
  // Bot at y=100, solid ground at y=50 -- the surface target (51) is nowhere near the bot's position,
  // so this must fall through into goToPosition/goToGoal's real pathfinding machinery. The fake bot
  // here is deliberately too bare for that machinery to succeed (no registry/version data), so it
  // fails -- but failing INSIDE goToPosition (logged as "Pathfinding stopped: ...") is exactly the
  // proof that the short-circuit did not fire for a genuine non-surface position.
  const bot = makeBot({ x: 10, y: 100, z: 5, surfaceBlockY: 50 });
  await goToSurface(bot);
  assert.doesNotMatch(bot.output, /already at the surface/i, 'must not take the no-op path when genuinely not at the surface');
  assert.match(bot.output, /pathfinding stopped/i, 'must actually attempt real travel');
});
