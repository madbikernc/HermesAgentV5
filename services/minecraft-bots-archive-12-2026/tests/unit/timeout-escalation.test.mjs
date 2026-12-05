// Version: 1.0.0
//
// Unit checks: pathfinding.js's escalating thinkTimeout on repeated same-position search timeouts
// (1.10.0, candidate #1 of two for the live mining-route livelock -- MINECRAFT_BOTS_RESTART_PLAN.md
// Phase 50, direct operator instruction "try both"). Same vm.runInContext(between(src,
// 'let cachedExclusionIds')) sandbox technique as stuck-burst.test.mjs/wedge-jump.test.mjs, for the
// same reason: tests/unit/_harness.mjs is independently broken (archived-file ENOENT, see that
// file's own header), so this runs standalone regardless of its state.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/timeout-escalation.test.mjs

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

async function makeBot() {
  const src = await readFile(root + 'pathfinding.js', 'utf8');
  class Movements { constructor() { this.blocksCantBreak = new Set(); this.exclusionAreasPlace = []; this.canDig = true; } }
  const bot = new EventEmitter();
  Object.assign(bot, {
    registry: { blocksArray: [] },
    pathfinder: { setMovements(m) { this.movements = m; }, setGoal() {}, isMoving: () => true, thinkTimeout: 1000 },
    pvp: {}, collectBlock: {}, entities: {}, blockAt: () => null,
    entity: {
      position: new V3(10, 64, 0),
      onGround: true,
      isCollidedHorizontally: false,
      isInWater: false,
      yaw: 0,
      velocity: { x: 0, y: 0, z: 0 },
    },
  });
  const c = vm.createContext({ console: { log() {}, error() {} }, Vec3: V3, SwimMovements: Movements, setTimeout, Date,
    installDoorSupport: () => {}, installSteppedGoto: () => {}, isProtectedBlockName: () => false, wouldBlockAccess: () => false });
  vm.runInContext(between(src, 'let cachedExclusionIds'), c);
  c.setupPathfinding(bot, { username: 'Amy' });
  return bot;
}

function timeoutAt(bot, pos) {
  bot.entity.position = pos;
  bot.emit('path_update', { status: 'timeout', path: [], visitedNodes: 1200, cost: 50, time: 1003 });
}

test('Timeout escalation: a second consecutive timeout at the same frozen position raises thinkTimeout', async () => {
  const bot = await makeBot();
  timeoutAt(bot, new V3(10, 64, 0));
  assert.equal(bot.pathfinder.thinkTimeout, 1000, 'one timeout alone is not "repeated" yet');
  timeoutAt(bot, new V3(10, 64, 0));
  assert.equal(bot.pathfinder.thinkTimeout, 1750, 'a second timeout with no real position change escalates by one step');
});

test('Timeout escalation: caps out rather than growing without bound', async () => {
  const bot = await makeBot();
  for (let i = 0; i < 6; i++) timeoutAt(bot, new V3(10, 64, 0));
  assert.equal(bot.pathfinder.thinkTimeout, 2500, 'escalation stops at the cap, never grows past it');
});

test('Timeout escalation: real position progress between timeouts never escalates', async () => {
  const bot = await makeBot();
  for (let i = 0; i < 5; i++) timeoutAt(bot, new V3(10 + i * 2, 64, 0)); // genuinely moving each time
  assert.equal(bot.pathfinder.thinkTimeout, 1000, 'real progress between timeouts is never mistaken for stuck');
});

test('Timeout escalation: a real search completion (any non-timeout status) resets back to base', async () => {
  const bot = await makeBot();
  timeoutAt(bot, new V3(10, 64, 0));
  timeoutAt(bot, new V3(10, 64, 0));
  assert.equal(bot.pathfinder.thinkTimeout, 1750, 'escalated once');
  bot.emit('path_update', { status: 'success', path: [{}], visitedNodes: 6, cost: 8.7, time: 12 });
  assert.equal(bot.pathfinder.thinkTimeout, 1000, 'a completed search resets the escalation entirely');
  timeoutAt(bot, new V3(10, 64, 0));
  assert.equal(bot.pathfinder.thinkTimeout, 1000, 'needs a fresh pair of consecutive timeouts again, not a lingering streak');
});
