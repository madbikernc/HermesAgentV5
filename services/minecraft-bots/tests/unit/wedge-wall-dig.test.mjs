// Version: 1.0.0
//
// Unit checks: pathfinding.js's wall-dig wedge assist (1.10.0, candidate #2 of two for the live
// mining-route livelock -- MINECRAFT_BOTS_RESTART_PLAN.md Phase 50, direct operator instruction
// "try both"). A hop can only clear a hop-clearable LIP; pinned against a single plain wall (not
// the fully-boxed shaft 1.9.0 already stands aside for), a hop decays straight back to the same
// wedge forever, so this digs through it instead -- gated on candidate #1's own recent-timeout
// signal so it can never fire mid-climbLeg (a real move already executing its own dig plan).
// Same vm.runInContext(between(src, 'let cachedExclusionIds')) sandbox technique as
// wedge-jump.test.mjs/stuck-burst.test.mjs, for the same reason: tests/unit/_harness.mjs is
// independently broken (archived-file ENOENT, see that file's own header), so this runs standalone
// regardless of its state.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/wedge-wall-dig.test.mjs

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

// Solid only at x=9 (one block west of the bot's x=10), z=0, both y=64 and y=65 -- a single wall
// blocking west, the other three cardinal sides (and every diagonal) genuinely open. Mirrors the
// live survey confirmed on Babs ("solid at (-1,+0,+0)/(-1,+0,+1)/(-1,+1,+1) = stone").
function wallBlockAt(pos) {
  if (pos.x === 9 && pos.z === 0 && (pos.y === 64 || pos.y === 65)) {
    return { boundingBox: 'block', name: 'stone', position: pos };
  }
  return null;
}

// Solid on all 4 cardinal neighbors at both heights around (10,64,0) -- climbLeg's own
// "stuck IN the shaft" shape, the case 1.9.0 already stands aside for.
function boxedInBlockAt(pos) {
  const dx = pos.x - 10, dz = pos.z - 0, dy = pos.y - 64;
  const isCardinal = (Math.abs(dx) === 1 && dz === 0) || (Math.abs(dz) === 1 && dx === 0);
  if (isCardinal && (dy === 0 || dy === 1)) return { boundingBox: 'block', name: 'stone', position: pos };
  return null;
}

async function makeBot({ blockAt = () => null } = {}) {
  const src = await readFile(root + 'pathfinding.js', 'utf8');
  class Movements {
    constructor() { this.blocksCantBreak = new Set(); this.exclusionAreasPlace = []; this.canDig = true; }
    safeToBreak() { return true; } // real SwimMovements.safeToBreak -- stubbed true, not under test here
  }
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

test('Wedge wall-dig: single-wall wedge with a recent timeout digs through instead of hopping', async () => {
  const bot = await makeBot({ blockAt: wallBlockAt });
  bot.emit('path_update', { status: 'timeout', path: [], visitedNodes: 1200, cost: 50, time: 1003 });
  wedgeTick(bot);
  wedgeTick(bot);
  await new Promise((r) => setTimeout(r, 10)); // let the fire-and-forget dig() chain settle
  assert.notEqual(bot.entity.velocity.y, 0.42, 'this wall case must not get the hop -- it cannot clear rock');
  assert.equal(bot.digCalls.length, 2, 'both the leg- and head-height blocks of the single blocking wall get dug');
});

test('Wedge wall-dig: the same single-wall wedge with no recent timeout still gets the ordinary hop', async () => {
  const bot = await makeBot({ blockAt: wallBlockAt });
  // No path_update emitted -- candidate #2's own gate means this must look exactly like the
  // pre-1.10.0 behavior when there is no positive evidence the search already gave up here.
  wedgeTick(bot);
  wedgeTick(bot);
  assert.equal(bot.entity.velocity.y, 0.42, 'without the recent-timeout gate, the old hop-only behavior is unchanged');
  assert.equal(bot.digCalls.length, 0, 'never digs without the gate');
});

test('Wedge wall-dig: a fully-boxed shaft still stands aside, never digs (boxedIn keeps priority)', async () => {
  const bot = await makeBot({ blockAt: boxedInBlockAt });
  bot.emit('path_update', { status: 'timeout', path: [], visitedNodes: 1200, cost: 50, time: 1003 });
  wedgeTick(bot);
  wedgeTick(bot);
  await new Promise((r) => setTimeout(r, 10));
  assert.notEqual(bot.entity.velocity.y, 0.42, 'boxedIn still stands aside from the hop, unchanged from 1.9.0');
  assert.equal(bot.digCalls.length, 0, "a fully-boxed shaft is climbLeg's own shape, never dug from here");
});

test('Wedge wall-dig: an ordinary open wedge (no solid side at all) still gets the plain hop', async () => {
  const bot = await makeBot(); // blockAt defaults to () => null -- nothing solid anywhere
  bot.emit('path_update', { status: 'timeout', path: [], visitedNodes: 1200, cost: 50, time: 1003 });
  wedgeTick(bot);
  wedgeTick(bot);
  assert.equal(bot.entity.velocity.y, 0.42, 'no wall found -- the tree-lip hop case from 1.7.0 is untouched');
  assert.equal(bot.digCalls.length, 0, 'nothing to dig when no single wall is identified');
});
