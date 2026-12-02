// Version: 1.1.0
//
// 1.1.0 (2026-12-01, found while verifying Phase 50's skills.js fix): pathfinding.js 1.9.0's
// boxedIn() helper (the Phase 49 wedge-assist stand-aside check) calls bot.entity.position
// .floored() and the result's .offset() on every wedged physicsTick -- this file's mock V3 had
// neither, so "two consecutive wedged ticks inject the jump impulse" (the one test that actually
// drives the assist to fire) crashed with "floored is not a function" the moment Phase 49 shipped,
// never caught because that change was verified with a targeted test run, not the full
// `node --test tests/unit/*.test.mjs` sweep. Added both methods to the mock, matching the real
// Vec3 API exactly (confirmed against the vendored library). blockAt stays a no-op null returner,
// so boxedIn() still short-circuits false on its first iteration, same observable behavior this
// test already asserted.
//
// 1.0.0: Unit checks: pathfinding.js's lateral wedge-recovery jump (1.7.0). Direct report, 2026-11-28
// ("still no victory. they have not noticeably moved in hours") -- a raw probe bot (forward+
// sprint+jump held, no pathfinder) got permanently wedged against this world's own tree terrain
// within 2-3 physics ticks: isCollidedHorizontally true, velocity.x/z both ~0, onGround false and
// never recovering, for 280+ ticks measured live. The existing 1.2.0 "resting against a step"
// assist can't reach this: its own gate requires jump to be HELD, but mineflayer-pathfinder never
// requests jump for a flat walk (confirmed live: jump=false throughout on the real bots). This
// file's own new listener triggers on the wedge signature itself instead.
//
// Same vm.runInContext(between(src, 'let cachedExclusionIds')) sandbox technique as
// stuck-burst.test.mjs, for the same reason: tests/unit/_harness.mjs is independently broken
// (archived-file ENOENT, see that file's own header), so this runs standalone regardless.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/wedge-jump.test.mjs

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

async function makeBot({ moving = true } = {}) {
  const src = await readFile(root + 'pathfinding.js', 'utf8');
  class Movements { constructor() { this.blocksCantBreak = new Set(); this.exclusionAreasPlace = []; this.canDig = true; } }
  const bot = new EventEmitter();
  Object.assign(bot, {
    registry: { blocksArray: [] },
    pathfinder: { setMovements(m) { this.movements = m; }, setGoal() {}, isMoving: () => moving },
    pvp: {}, collectBlock: {}, entities: {}, blockAt: () => null,
    getControlState: () => false, // unrelated 1.2.0 assist's own gate -- keep it a no-op here
    entity: {
      position: new V3(10, 64, 0),
      isInWater: false,
      onGround: false,
      isCollidedHorizontally: false,
      velocity: { x: 0, y: -0.078, z: 0 },
    },
  });
  const c = vm.createContext({ console: { log() {}, error() {} }, Vec3: V3, SwimMovements: Movements, setTimeout, Date,
    installDoorSupport: () => {}, installSteppedGoto: () => {}, isProtectedBlockName: () => false, wouldBlockAccess: () => false });
  vm.runInContext(between(src, 'let cachedExclusionIds'), c);
  c.setupPathfinding(bot, { username: 'Amy' });
  return bot;
}

function wedgeTick(bot) {
  bot.entity.onGround = false;
  bot.entity.isCollidedHorizontally = true;
  bot.entity.velocity = { x: 0, y: -0.078, z: 0 };
  bot.emit('physicsTick');
}

test('Wedge jump: two consecutive wedged ticks inject the jump impulse', async () => {
  const bot = await makeBot();
  wedgeTick(bot);
  assert.notEqual(bot.entity.velocity.y, 0.42, 'one wedged tick alone is not enough yet');
  wedgeTick(bot);
  assert.equal(bot.entity.velocity.y, 0.42, 'a second consecutive wedged tick fires the assist');
});

test('Wedge jump: genuine horizontal movement never triggers it', async () => {
  const bot = await makeBot();
  for (let i = 0; i < 5; i++) {
    bot.entity.onGround = false;
    bot.entity.isCollidedHorizontally = true;
    bot.entity.velocity = { x: 0.2, y: -0.078, z: 0.1 }; // real sprint-speed velocity, not wedged
    bot.emit('physicsTick');
  }
  assert.notEqual(bot.entity.velocity.y, 0.42, 'moving at real speed is never mistaken for a wedge');
});

test('Wedge jump: a non-wedged tick in between resets the streak', async () => {
  const bot = await makeBot();
  wedgeTick(bot);
  bot.entity.isCollidedHorizontally = false; // briefly freed -- the streak must not carry over
  bot.emit('physicsTick');
  wedgeTick(bot);
  assert.notEqual(bot.entity.velocity.y, 0.42, 'only one fresh wedged tick since the interruption -- not fired yet');
});

test('Wedge jump: never fires while not pursuing a goal', async () => {
  const bot = await makeBot({ moving: false });
  wedgeTick(bot);
  wedgeTick(bot);
  wedgeTick(bot);
  assert.notEqual(bot.entity.velocity.y, 0.42, 'no active goal -- nothing to rescue');
});

test('Wedge jump: never fires once already onGround', async () => {
  const bot = await makeBot();
  for (let i = 0; i < 5; i++) {
    bot.entity.onGround = true; // standing normally -- collidedHorizontally alone proves nothing here
    bot.entity.isCollidedHorizontally = true;
    bot.entity.velocity = { x: 0, y: -0.078, z: 0 };
    bot.emit('physicsTick');
  }
  assert.notEqual(bot.entity.velocity.y, 0.42, 'onGround is the ordinary resting state, not a wedge');
});
