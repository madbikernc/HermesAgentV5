// Version: 1.0.0
//
// Unit checks: pathfinding.js's stuck-burst recovery-before-abandon (1.11.0, candidate #2 of two
// for "goal completions keep getting interrupted" -- MINECRAFT_BOTS_RESTART_PLAN.md Phase 52,
// direct operator instruction "try both"). Live incident: the stuck-burst detector (1.5.0) killed
// a perfectly fine `!smeltItem` furnace-approach goal with `Pathfinding stopped: The goal was
// changed before it could be completed!` after 3 consecutive "stuck" resets at a frozen position
// -- the IDENTICAL command then succeeded, unaided, 34 seconds later on the very next decision
// tick. The goal was never actually unreachable; the detector just never gave the SAME hop/wall-dig
// recovery the physicsTick wedge assist already owns a chance to help before paying the cost of
// setGoal(null). This file checks that one-shot grace is real (tried exactly once per burst, never
// looped) and bounded (falls straight through to the original abandon-on-the-3rd-reset behavior
// stuck-burst.test.mjs already covers, whenever there's nothing the recovery can do).
// Same vm.runInContext(between(src, 'let cachedExclusionIds')) sandbox technique as
// stuck-burst.test.mjs/wedge-wall-dig.test.mjs, for the same reason: tests/unit/_harness.mjs is
// independently broken (archived-file ENOENT, see that file's own header), so this runs standalone
// regardless of its state.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/stuck-burst-recovery.test.mjs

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

// Same single-wall and fully-boxed survey shapes wedge-wall-dig.test.mjs already uses, reused here
// so the stuck-burst handler's OWN recovery try is confirmed to reuse the identical helpers (and
// therefore the identical guarantees -- never cuts a shelter wall, never fights a real climb) the
// physicsTick wedge assist already relies on, not a second, independently-written check.
function wallBlockAt(pos) {
  if (pos.x === 9 && pos.z === 0 && (pos.y === 64 || pos.y === 65)) {
    return { boundingBox: 'block', name: 'stone', position: pos };
  }
  return null;
}
function boxedInBlockAt(pos) {
  const dx = pos.x - 10, dz = pos.z - 0, dy = pos.y - 64;
  const isCardinal = (Math.abs(dx) === 1 && dz === 0) || (Math.abs(dz) === 1 && dx === 0);
  if (isCardinal && (dy === 0 || dy === 1)) return { boundingBox: 'block', name: 'stone', position: pos };
  return null;
}

async function makeBot({ blockAt = () => null, onGround = false, isCollidedHorizontally = true } = {}) {
  const src = await readFile(root + 'pathfinding.js', 'utf8');
  class Movements {
    constructor() { this.blocksCantBreak = new Set(); this.exclusionAreasPlace = []; this.canDig = true; }
    safeToBreak() { return true; }
  }
  let goal = 'the-goal';
  const bot = new EventEmitter();
  bot.digCalls = [];
  Object.assign(bot, {
    registry: { blocksArray: [] },
    pathfinder: { setMovements(m) { this.movements = m; }, setGoal(g) { goal = g; }, isMoving: () => true },
    pvp: {}, collectBlock: {}, entities: {}, blockAt,
    getControlState: () => false,
    dig: async (block) => { bot.digCalls.push(block); },
    entity: {
      position: new V3(10, 64, 0),
      onGround,
      isCollidedHorizontally,
      isInWater: false,
      yaw: 0,
      velocity: { x: 0, y: -0.078, z: 0 },
    },
  });
  const c = vm.createContext({ console: { log() {}, error() {} }, Vec3: V3, SwimMovements: Movements, setTimeout, Date,
    installDoorSupport: () => {}, installSteppedGoto: () => {}, isProtectedBlockName: () => false, wouldBlockAccess: () => false });
  vm.runInContext(between(src, 'let cachedExclusionIds'), c);
  c.setupPathfinding(bot, { username: 'Amy' });
  return { bot, goalRef: () => goal };
}

test('Stuck burst recovery: a single-wall wedge gets one wall-dig try before abandoning, then abandons for real', async () => {
  const { bot, goalRef } = await makeBot({ blockAt: wallBlockAt });
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck'); // 3rd -- recovery's one try fires instead of abandoning
  await new Promise((r) => setTimeout(r, 10)); // let the fire-and-forget dig() chain settle
  assert.notEqual(goalRef(), null, 'the wall-dig recovery got one try -- the goal must survive this burst');
  assert.equal(bot.digCalls.length, 2, 'both blocks of the single wall get dug, same as the physicsTick assist');

  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck'); // a second full burst, still frozen -- recovery already spent this cycle
  assert.equal(goalRef(), null, 'recovery already tried once -- a repeat burst still abandons for real (bounded, not a loop)');
});

test('Stuck burst recovery: a fully-boxed shaft never digs, still abandons on schedule', async () => {
  const { bot, goalRef } = await makeBot({ blockAt: boxedInBlockAt });
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(goalRef(), null, "climbLeg's own fully-boxed shape is never the recovery's to dig -- abandons immediately");
  assert.equal(bot.digCalls.length, 0, 'boxedIn stands aside here exactly like the physicsTick assist does');
});

test('Stuck burst recovery: an open wedge with no wall gets a hop try, not a dig, before abandoning', async () => {
  const { bot, goalRef } = await makeBot(); // blockAt defaults to () => null -- nothing solid anywhere
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  assert.notEqual(goalRef(), null, 'the hop recovery got one try -- the goal must survive this burst');
  assert.equal(bot.entity.velocity.y, 0.42, 'no wall found -- the plain hop is tried, same fallback the physicsTick assist uses');
  assert.equal(bot.digCalls.length, 0, 'nothing to dig when no single wall is identified');
});

test('Stuck burst recovery: not even collided horizontally (not a wedge shape at all) still abandons immediately', async () => {
  const { bot, goalRef } = await makeBot({ onGround: true, isCollidedHorizontally: false });
  bot.emit('path_reset', 'stuck');
  bot.emit('path_reset', 'stuck');
  assert.notEqual(goalRef(), null, 'two consecutive stuck resets alone do not give up yet');
  bot.emit('path_reset', 'stuck');
  assert.equal(goalRef(), null, 'resting normally is not a shape the recovery was built for -- straight to the original abandon');
  assert.equal(bot.digCalls.length, 0, 'never attempts to dig when the stuck reason has no wedge signature at all');
});
