// Version: 1.3.0
//
// 1.3.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 49, direct operator instruction "try
// both, see if one or both work"): new regression for pathfinding.js 1.9.0's wedge assist, which
// now stands aside when fully boxed in on all 4 cardinal sides, rather than firing its hop into a
// pillar move it cannot help -- the fix live A/B testing actually kept for the sealed-in-rock
// livelock Phase 48/49 root-caused. Checked by source scan, same reasoning as the canDig checks
// below -- setupPathfinding()'s listeners close over bot-internal state not worth mocking just to
// prove this is wired in. The other candidate tried alongside it (disabling climbLeg()'s own
// allow1by1towers, swim-movements.js) was reverted after the SAME live A/B testing found it
// regressed the search instead of fixing anything -- its own guard below now asserts the opposite,
// that climbLeg() must NOT touch allow1by1towers, so that regression can't be silently reintroduced.
//
// 1.2.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 48, direct operator instruction "open
// investigation"): new regression for skills.js 1.12.1's canDig=false fix. Every direct
// GoalInvert-based retreat/back-away maneuver (placeBlock()'s back-away-before-placing,
// defendSelf()'s melee retreat, moveAwayFromEntity(), avoidEnemies()) built a bare, digging-
// enabled Movements and handed it straight to goto()/setGoal(), bypassing goToGoal()'s own
// non-destructive preference entirely. Live-reproduced on dgx-spark: backing away from an
// already-placed fence post mid-pen-build became expensive enough that digging straight down
// through the test arena's floor scored cheaper than detouring, dropping the bot ~147 blocks and
// exhausting the search budget on the climb back up. Two checks: the four direct-GoalInvert call
// sites each disable canDig on their own Movements, and goToGoal()'s own "non-destructive" path
// (which moveAway()/placeBlock()'s approach-nav/tillAndSow()/activateNearestBlock() all route
// through) is genuinely canDig:false rather than just a lower digCost, a second instance of the
// same gap found while writing this test. Both fail on the pre-fix source.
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

function extractFunction(src, name) {
  const start = src.indexOf(`export async function ${name}(`);
  assert(start >= 0, `${name}() not found`);
  const end = src.indexOf('\nexport async function', start + 1);
  return src.slice(start, end >= 0 ? end : undefined);
}

test('skills.js: every direct GoalInvert-to-goto/setGoal retreat maneuver disables canDig on its own throwaway Movements (live fall-through-floor bug, Ranching scenario, Phase 48)', async () => {
  const src = (await readFile(new URL('../../skills.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');

  // These four call GoalInvert and consume it via goto()/setGoal() directly -- never through
  // goToGoal()'s own non-destructive-preferred logic -- so each must disable canDig itself.
  for (const name of ['placeBlock', 'defendSelf', 'moveAwayFromEntity', 'avoidEnemies']) {
    const body = extractFunction(src, name);
    assert.match(body, /new pf\.goals\.GoalInvert\(/,
      `${name}() is expected to still contain a direct GoalInvert retreat maneuver`);
    assert.match(body, /\.canDig\s*=\s*false/,
      `${name}()'s retreat maneuver must disable canDig on its Movements -- an un-flagged bare ` +
      `Movements defaults to canDig:true and will dig through floors/walls to satisfy "move away"`);
  }
});

test('skills.js: goToGoal()\'s "non-destructive" path is genuinely non-destructive -- canDig disabled, not just a higher dig cost (live bug: moveAway()/placeBlock()-approach/tillAndSow()/activateNearestBlock() all route through this and shared the same fall-through-floor risk)', async () => {
  const src = (await readFile(new URL('../../skills.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');
  const body = extractFunction(src, 'goToGoal');

  const nonDestructiveDecl = body.indexOf('const nonDestructiveMovements');
  assert(nonDestructiveDecl >= 0, 'goToGoal() must declare its own nonDestructiveMovements');
  const destructiveDecl = body.indexOf('const destructiveMovements');
  assert(destructiveDecl > nonDestructiveDecl, 'destructiveMovements must be declared after nonDestructiveMovements');

  const nonDestructiveBlock = body.slice(nonDestructiveDecl, destructiveDecl);
  assert.match(nonDestructiveBlock, /nonDestructiveMovements\.canDig\s*=\s*false/,
    'a merely higher digCost still permits digging -- "non-destructive" must mean canDig:false, not just discouraged');
});

test('swim-movements.js: climbLeg() must NOT disable allow1by1towers (Phase 49 live A/B finding: tried once, confirmed live to regress the search -- without the pillar move\'s cheap shortcut it never again returned status=success within budget, timing out the full 240s scenario window instead of the livelock it was meant to replace)', async () => {
  const src = (await readFile(new URL('../../swim-movements.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');
  const start = src.indexOf('async function climbLeg(');
  assert(start >= 0, 'climbLeg() not found');
  const end = src.indexOf('\nexport function installSteppedGoto', start + 1);
  assert(end > start, 'installSteppedGoto() not found after climbLeg()');
  const body = src.slice(start, end);

  assert.doesNotMatch(body, /movements\.allow1by1towers\s*=/,
    'climbLeg() must leave allow1by1towers alone -- confirmed live this regresses the search, not a safe tightening');
});

test('pathfinding.js: the wedge assist stands aside when fully boxed in on all 4 cardinal sides, instead of hopping into a pillar move it cannot help (Phase 49 live sealed-in-rock livelock fix)', async () => {
  const src = (await readFile(new URL('../../pathfinding.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');
  const start = src.indexOf('export function setupPathfinding(');
  assert(start >= 0, 'setupPathfinding() not found');
  const body = src.slice(start);

  assert.match(body, /function boxedIn\(bot\)\s*\{/, 'must define a boxedIn() helper');

  const resetIdx = body.indexOf('wedgeStreak = 0;\n    if (boxedIn(bot)) return;');
  assert(resetIdx >= 0,
    'the wedge-assist listener must reset the streak, then check boxedIn(bot) and stand aside, BEFORE injecting the vel.y hop');
  const hopIdx = body.indexOf('bot.entity.velocity.y = 0.42;', resetIdx);
  assert(hopIdx > resetIdx, 'the boxedIn() stand-aside check must come before the hop it is meant to suppress');
});
