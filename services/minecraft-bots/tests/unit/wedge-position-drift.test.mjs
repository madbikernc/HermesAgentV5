// Version: 1.0.0
//
// Unit checks: pathfinding.js's position-based wedge companion signal (1.11.0, candidate #1 of
// two for "goal completions keep getting interrupted" -- MINECRAFT_BOTS_RESTART_PLAN.md Phase 52,
// direct operator instruction "try both"). Live incident: Babs wedged in a diorite nook for 7+
// seconds (three full ~3.5s library stuck-timeouts, zero net displacement) with an oscillating
// instantaneous velocity (0.017) that sat just over WEDGE_VELOCITY_EPSILON (0.01) the entire time
// -- the existing velocity-only wedge check never read this as "wedged," not even once, so it
// never got a shot at the hop/wall-dig recovery before the stuck-burst detector abandoned the
// whole goal. This file drives a controllable fake Date through the sandbox (pathfinding.js only
// ever calls Date.now(), confirmed by reading every usage in the sliced source) so the
// WEDGE_POSITION_WINDOW_MS clock can be advanced deterministically without a real sleep.
// Same vm.runInContext(between(src, 'let cachedExclusionIds')) sandbox technique as
// wedge-jump.test.mjs/wedge-wall-dig.test.mjs, for the same reason: tests/unit/_harness.mjs is
// independently broken (archived-file ENOENT, see that file's own header), so this runs standalone
// regardless of its state.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/wedge-position-drift.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import vm from 'node:vm';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, start);
  const to = end ? source.indexOf(end, from + start.length) : source.length;
  assert(to > from, end);
  return source.slice(from, to).replace(/export /g, '');
}

class V3 {
  constructor(x, y, z) { Object.assign(this, { x, y, z }); }
  distanceTo(o) { return Math.hypot(this.x - o.x, this.y - o.y, this.z - o.z); }
  floored() { return new V3(Math.floor(this.x), Math.floor(this.y), Math.floor(this.z)); }
  offset(dx, dy, dz) { return new V3(this.x + dx, this.y + dy, this.z + dz); }
}

// Solid only at x=9 (one block west of the bot's x=10), z=0, both y=64 and y=65 -- same single-wall
// shape wedge-wall-dig.test.mjs uses, reused here to confirm the position signal feeds the SAME
// dig-through gate the velocity signal already does, not a separate code path.
function wallBlockAt(pos) {
  if (pos.x === 9 && pos.z === 0 && (pos.y === 64 || pos.y === 65)) {
    return { boundingBox: 'block', name: 'stone', position: pos };
  }
  return null;
}

async function makeBot({ blockAt = () => null } = {}) {
  const src = await readFile(root + 'pathfinding.js', 'utf8');
  class Movements {
    constructor() { this.blocksCantBreak = new Set(); this.exclusionAreasPlace = []; this.canDig = true; }
    safeToBreak() { return true; }
  }
  let fakeNow = 1_000_000;
  const bot = new EventEmitter();
  bot.digCalls = [];
  Object.assign(bot, {
    registry: { blocksArray: [] },
    pathfinder: { setMovements(m) { this.movements = m; }, setGoal() {}, isMoving: () => true },
    pvp: {}, collectBlock: {}, entities: {}, blockAt,
    getControlState: () => false, // unrelated 1.2.0 land-stuck assist's own gate -- keep it a no-op here
    dig: async (block) => { bot.digCalls.push(block); },
    entity: {
      position: new V3(10, 64, 0),
      isInWater: false,
      onGround: false,
      isCollidedHorizontally: false,
      velocity: { x: 0, y: -0.078, z: 0 },
    },
  });
  const FakeDate = { now: () => fakeNow };
  const c = vm.createContext({ console: { log() {}, error() {} }, Vec3: V3, SwimMovements: Movements, setTimeout, Date: FakeDate,
    installDoorSupport: () => {}, installSteppedGoto: () => {}, isProtectedBlockName: () => false, wouldBlockAccess: () => false });
  vm.runInContext(between(src, 'let cachedExclusionIds'), c);
  c.setupPathfinding(bot, { username: 'Amy' });
  return { bot, advance: (ms) => { fakeNow += ms; } };
}

function wedgeTick(bot, { velX = 0.017 } = {}) {
  bot.entity.onGround = false;
  bot.entity.isCollidedHorizontally = true;
  bot.entity.velocity = { x: velX, y: -0.078, z: 0 };
  bot.emit('physicsTick');
}

test('Wedge position drift: oscillating velocity above the epsilon still trips the hop once held past the window', async () => {
  const { bot, advance } = await makeBot();
  wedgeTick(bot); // anchors the position -- velocity (0.017) alone never reads as wedged
  assert.notEqual(bot.entity.velocity.y, 0.42, 'anchor just set -- window has not elapsed yet');
  advance(1499);
  wedgeTick(bot); // still inside the window by 1ms
  assert.notEqual(bot.entity.velocity.y, 0.42, 'one tick short of the window -- not fired yet');
  advance(1);
  wedgeTick(bot); // window satisfied -- 1st wedged tick (WEDGE_TICK_THRESHOLD = 2)
  assert.notEqual(bot.entity.velocity.y, 0.42, 'window just satisfied -- needs one more consecutive tick');
  wedgeTick(bot); // 2nd consecutive wedged tick
  assert.equal(bot.entity.velocity.y, 0.42, 'held position past the window for 2 consecutive ticks -- fires the hop');
});

test('Wedge position drift: real position progress restarts the window instead of carrying it over', async () => {
  const { bot, advance } = await makeBot();
  wedgeTick(bot); // anchor set at t0
  advance(1600); // past the window...
  bot.entity.position = new V3(10.2, 64, 0); // ...but she genuinely moved just before this tick
  wedgeTick(bot); // this tick's drift check sees the move and restarts the anchor at the current time
  assert.notEqual(bot.entity.velocity.y, 0.42, 'real drift past the epsilon restarts the anchor -- not wedged');
  advance(100); // nowhere near a full window since the restart
  wedgeTick(bot);
  wedgeTick(bot);
  assert.notEqual(bot.entity.velocity.y, 0.42,
    'only 100ms have passed since the restarted anchor -- if the old t0 had carried over instead, ' +
    '1600+100ms would have wrongly satisfied the window already');
});

test('Wedge position drift: onGround never accumulates a window at all', async () => {
  const { bot, advance } = await makeBot();
  for (let i = 0; i < 3; i++) {
    bot.entity.onGround = true;
    bot.entity.isCollidedHorizontally = true;
    bot.entity.velocity = { x: 0.017, y: -0.078, z: 0 };
    bot.emit('physicsTick');
    advance(1600);
  }
  assert.notEqual(bot.entity.velocity.y, 0.42, 'onGround is the ordinary resting state, never tracked as a wedge candidate');
});

test('Wedge position drift: pinned against a single wall digs through instead of hopping, same as the velocity path', async () => {
  const { bot, advance } = await makeBot({ blockAt: wallBlockAt });
  bot.emit('path_update', { status: 'timeout', path: [], visitedNodes: 1200, cost: 50, time: 1003 }); // candidate #1's own recent-timeout gate
  wedgeTick(bot);
  advance(1600);
  wedgeTick(bot);
  wedgeTick(bot);
  await new Promise((r) => setTimeout(r, 10)); // let the fire-and-forget dig() chain settle
  assert.notEqual(bot.entity.velocity.y, 0.42, 'a single wall cannot be cleared by a hop -- digs instead');
  assert.equal(bot.digCalls.length, 2, 'both the leg- and head-height blocks of the single blocking wall get dug');
});
