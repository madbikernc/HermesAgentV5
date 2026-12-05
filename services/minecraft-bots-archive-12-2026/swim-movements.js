// Version: 1.11.0
//
// 1.11.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 49, direct operator instruction "try
// both, see if one or both work"): tried, and reverted, disabling movements.allow1by1towers for
// climbLeg()'s own goto as the other of two candidate fixes for the sealed-in-rock livelock
// (pathfinding.js's own 1.9.0 changelog has the full live-evidence narrative and the fix that was
// actually kept). The reasoning that led here was sound and confirmed directly against
// node_modules/mineflayer-pathfinder/lib/movements.js's getMoveUp (gated only on this flag, true
// by default): it's a scaffold "pillar" move, break the block above/place one underfoot/jump,
// that climbs straight up the SAME x,z column, cheaper than this function's own diagonal
// staircase step once digCost is cut to CLIMB_DIG_COST for the leg, so astar fronts the climb
// with a run of cheap vertical pillar moves before ever taking the lateral step toward (toX,
// toZ) -- exactly the fully-enclosed shaft the live block survey caught her in. But live A/B
// testing (both candidates run against the same scenario) found disabling the move outright
// REGRESSES the search: without its cheap shortcut the search never again returned a single
// status=success within budget, timing out for the full 240s scenario window instead of
// livelocking fast -- worse, not better. See climbLeg()'s own comment, right where the disable
// used to be, for the kept explanation of why this stays as-is.
//
// 1.10.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 39): new markPenFence()/isPenFence(),
// a position-based registry for ranching-skills.js's buildPen() -- the exact pattern
// isLivingSpaceWall() (shelter.js) already established for shelters, now extended to pens so
// safeToBreak() never lets incidental digging cut through a pen's own fence (real incident: an
// axe-wielding bot did exactly that because the pen stood against the shelters and the fence was
// the only way through). Owned here rather than in shelter.js or ranching-skills.js specifically
// to avoid a real import cycle (ranching-skills.js -> skills.js -> this file).
//
// 1.9.0 (2026-11-27, direct report: "if they are trapped underground, they need to dig up in a
// diagonal, creating stairs to the surface"): climbLeg() no longer climbs a pure vertical shaft
// (GoalY) -- it targets a diagonal GoalBlock instead, snapped to the nearest compass direction
// toward the goal's own horizontal position (or her current facing if the goal has none), at a
// clean 1-block-up-per-1-block-forward slope. A straight-up shaft needed a real jump every
// single block with nothing underfoot but air between them; a staircase is solid rock already
// there underfoot at every step, the real player technique for this, and relies on the same
// landing-triggered jump the smooth assist in pathfinding.js now makes reliable. Applies to
// every climbLeg() caller (sealed-in-rock and the 1.8.0 open-sky force fallback alike), not just
// the "trapped underground" case named in the request -- the shape is better in all of them.
//
// 1.8.0 (2026-11-27, direct report: "unresponsive" bots root-caused further -- Amy genuinely stuck
// 5+ minutes below a sheer 11-block open-air cliff): climbLeg()'s own rockOverhead gate was a
// deliberate choice ("under open sky nothing changes -- a valley's way up is walking round, not
// tunnelling through the hillside," 1.7.0 above) -- correct when walking round actually works, but
// confirmed live (terrain scan via RCON) that this specific climb has no walk-round route within
// the search budget: the normal full search times out, and the stepped-goto fallback's own "walk
// to the closest reachable point" leg ALSO fails outright (that point sits inside the cliff face,
// not yet dug to), so the whole leg threw with no further fallback -- repeating identically every
// retry, forever. climbLeg() now takes an optional `force` flag that skips the rockOverhead check;
// installSteppedGoto's catch block passes it only as a LAST resort, after the walk-to-end attempt
// has already thrown NoPath/Timeout -- walking round is still tried first and still preferred, this
// only kicks in once that's demonstrably not working for this leg.
//
// 1.6.0 (2026-11-07) -- installSteppedGoto(): a NoPath/Timeout that still carries a partial path is
// walked to its end and searched again from there, instead of failing.
//
// 1.5.1 (2026-10-11) -- isDoorway() exported: the new shelter-integrity check (index.js) and the
// new door placement in "build" (actions.js) both need "is a real door/gate standing here," the
// same question this already answered, not a second definition of it.
//
// 1.5.0 (2026-10-07) -- direct request: "shelters should not be compromised by random digging or
// by random decisions that don't leverage a door." safeToBreak now refuses any block in a living
// space's shell (shelter.js), which is the position-based answer three rounds of digCost tuning
// could not express -- see that file's own header, and MAX_DIG_LABOR_COST below for the tradeoff
// this finally sidesteps.
//
// 1.2.0 (2026-09-25) -- direct report: bots can't get in or out of a building through its doors,
// "even when the doors are open." Doors and fence gates are now judged by their current state
// (applyDoorState): open = walkable, a closed wooden door or gate = opened on the way through.
// installDoorSupport keeps doorway waypoints on the floor and never shuts an already-open door.
//
// 1.4.0 (2026-09-25) -- closed doors and gates are opened by installDoorOpener just before she
// reaches them, not by pathfinder's "use this block" step: after that step its executor stays in
// block-placing mode and crashes the process (placingBlock.y of undefined) when she carries blocks.
//
// 1.3.0 (2026-09-25) -- bots close doors and gates behind themselves (installDoorCloser), except
// near another player or while herd_to_pen holds doors open (holdDoorsOpen).
//
// 1.0.0 (2026-09-07) -- direct request: "build the water crossing mechanic," following the
// anti-drowning reflex (index.js 2.29.0), which fixes SURVIVAL but not CAPABILITY: stock
// mineflayer-pathfinder can already cross the surface of open water just fine (getMoveForward
// applies movements.liquidCost at a constant Y-level), but it can never generate a move that
// changes Y-level while the bot is already standing in liquid -- confirmed directly against its
// own source (node_modules/mineflayer-pathfinder/lib/movements.js): getMoveDown() and
// getMoveUp() both unconditionally `return` (no move at all, not just an expensive one) the
// moment the current block is liquid. That means a bot who dives down a submerged bank, falls
// into water deeper than one block, or needs to resurface partway across a crossing has no path
// pathfinding can offer -- not "discouraged," genuinely absent from the search graph. Confirmed
// live: bots stuck in repeated path_update status=timeout / path_reset: goal_updated loops right
// after this world's own coastal-village seed put real water between them and several goals.
//
// SwimMovements overrides just those two methods to allow vertical travel through WATER
// specifically -- checked by block name, not the library's own generic `liquid` flag, because
// that flag does not distinguish water from lava (confirmed: Movements' own constructor adds
// BOTH registry.blocksByName.water.id and .lava.id to `this.liquids`). Falling through to the
// stock implementation whenever the current block isn't water means lava's vertical-movement
// refusal is completely unchanged -- this only ever opens up water. Costed the same as
// horizontal liquid travel (this.liquidCost, currently 20 -- see index.js's own comment on it)
// so a dry route is still preferred whenever one exists within searchRadius; this only makes a
// water crossing POSSIBLE, not cheap.
import pathfinderPkg from "mineflayer-pathfinder";
import Move from "mineflayer-pathfinder/lib/move.js";
import nbt from "prismarine-nbt";
import { Vec3 } from "vec3";
import { isLivingSpaceWall } from "./shelter.js";

const { Movements } = pathfinderPkg;

// Real incident this closes (MINECRAFT_BOTS_RESTART_PLAN.md Phase 39): an axe-wielding bot cut
// through its own pen's only fence because the pen stood against the shelters and the fence was
// the only way through. isLivingSpaceWall (shelter.js) answers the identical "never dig through
// THIS specific structure" question for shelters by position, not block type -- a pen needs the
// same kind of registry, not a second type-based rule (a fence is also used decoratively
// elsewhere and must stay breakable there). Owned here, not in ranching-skills.js or shelter.js,
// so this file never has to import either -- ranching-skills.js imports markPenFence() from here
// instead, the same one-way direction skills.js's own existing import of this file already goes.
const penFences = new Set();
const fenceKey = (pos) => `${pos.x},${pos.y},${pos.z}`;
export function markPenFence(pos) { penFences.add(fenceKey(pos)); }
export function isPenFence(pos) { return penFences.has(fenceKey(pos)); }

function isWater(block) {
  return !!block && (block.name === "water" || block.name === "flowing_water" || block.name === "bubble_column");
}

// 1.1.0 (2026-09-21) -- direct report ("they still destroy walls instead of using doors") after
// two prior swings at the SAME digCost knob (index.js 2.79.0/2.81.0) both ended up wrong in
// opposite directions: 30 was strong enough to deter, but blew the search-cost budget for a slow
// dig and made real exits unreachable (§47); 5 fixed that, but made a well-tooled dig nearly free
// again (§this section), reopening the original wall-vs-door gap. Root cause, confirmed by
// directly measuring `block.digTime()` (the same call movements.js's own safeOrBreak makes):
// digTime for the SAME block varies over 100x depending on what tool the bot happens to own --
// cobblestone measured 100ms with a netherite pickaxe + efficiency 5, 10000ms with no tool at
// all. `laborCost = (1 + 3*digTime/1000) * digCost` means those two cases scale by roughly 1.3x
// and 31x the same digCost respectively -- no single flat digCost can be both a meaningful
// deterrent for the common (well-tooled) case and safe against the same maxCost pruning §47
// already fixed once for the rare (untooled/slow) case; raising it enough for the former
// recreates the latter's crisis outright. Capping the labor-cost contribution directly
// sidesteps the tradeoff instead of chasing an unsatisfiable single number: MAX_DIG_LABOR_COST
// bounds what any ONE dig step can cost the search regardless of digTime, so it can never
// single-handedly exceed the ~48-58 budget (bot.pathfinder.searchRadius=48), while digCost
// itself (15, unchanged intent from §44/§47, just now actually reaching well-tooled digs) still
// sets a real, comparable-to-a-real-detour cost for the common case the cap doesn't touch.
// Flagged: a route needing 3+ digs in one path could still approach the budget even capped
// (3 * 20 = 60) -- not addressed here since no live report has ever shown more than one dig
// being the actual blocker, matching liquidCost's own still-open flag from §47.
// mineflayer-pathfinder 2.4.5 decides passability from the block TYPE's boundingBox, which is
// "block" for every door and fence gate whether open or closed, and only treats names containing
// "gate" as openable. So an open door or open gate was a solid wall (and doors are in
// blocksCantBreak, so no route at all), and a closed door was never opened. Judge them by state
// instead: open = walkable; a closed wooden door or gate = walkable too, because installDoorOpener
// opens it just before she gets there. (Not pathfinder's own "use this block" step: its executor
// never leaves block-placing mode afterwards, and on the next tick it crashes the whole process
// when she carries any placeable block -- Babs, three times in eight minutes, 2026-09-25.) Iron
// doors only open by redstone. A door is never something to stand on.
export function applyDoorState(b) {
  const name = b?.name;
  const door = !!name?.endsWith("_door");
  if (!door && !name?.endsWith("_fence_gate")) return b;
  if (door) b.physical = false;
  const props = b.getProperties?.() || {};
  b.openable = false; // never pathfinder's "use" step (see above)
  if (props.open || name !== "iron_door") b.safe = true;
  return b;
}

// The block she walks through in a doorway: a door's lower half, or a fence gate. Exported
// 2026-10-11 for the shelter-integrity check (index.js) and door placement ("build", actions.js) --
// "does a real door/gate stand here" is exactly this same question, not a second definition of it.
export function isDoorway(block) {
  const name = block?.name;
  if (name?.endsWith("_fence_gate")) return true;
  return !!name?.endsWith("_door") && block.getProperties?.().half === "lower";
}

export function isOpenDoorOrGate(block) {
  const name = block?.name;
  return !!(name?.endsWith("_door") || name?.endsWith("_fence_gate")) && block.getProperties?.().open === true;
}

// Pathfinder's path clean-up (postProcessPath) lifts each waypoint onto the top of whatever shape
// fills its block -- right for a slab or carpet, but in a doorway that block is the door, so the
// waypoint landed ON the door's lower half, one block up, and the bot tried to climb it forever
// (live, 2026-09-25). Clean-up also stops at the first "use a block" step, leaving a closed door's
// waypoint on the block's corner, exactly where the opened door's panel swings to. Any waypoint in
// or lifted over a doorway goes back to the centre of the door block, at floor level.
export function fixDoorWaypoints(bot, path) {
  for (const point of path) {
    const fx = Math.floor(point.x), fz = Math.floor(point.z);
    for (const dy of [0, -1]) {
      const block = bot.blockAt(new Vec3(fx, Math.floor(point.y) + dy, fz));
      if (!isDoorway(block)) continue;
      point.x = fx + 0.5;
      point.y = block.position.y;
      point.z = fz + 0.5;
      break;
    }
  }
}

// Called once per bot after the pathfinder plugin loads (index.js, and the live tests). path_update
// fires synchronously before pathfinder adopts results.path, so fixing the points there is enough.
// Pathfinder's executor also "uses" a door on the route even if someone opened it after the path
// was planned, which would shut it in the bot's face -- skipped, but only while pathfinding, so
// herd_to_pen still closes its gate deliberately after she has stopped.
export function installDoorSupport(bot) {
  const route = { path: [] }; // pathfinder's live path array: it shifts points off as she reaches them
  bot.on("path_update", (results) => {
    fixDoorWaypoints(bot, results.path);
    route.path = results.path;
  });
  const activateBlock = bot.activateBlock.bind(bot);
  bot.activateBlock = (block, ...rest) => (bot.pathfinder.isMoving() && isOpenDoorOrGate(block)
    ? Promise.resolve() : activateBlock(block, ...rest));
  installDoorOpener(bot, activateBlock, route);
  installDoorCloser(bot, activateBlock);
}

// Direct request, 2026-11-07: "pathfinder should operate within its limit to find the best way in
// the DIRECTION of the target... travel... pathfind again." searchRadius 48 (index.js) is a cost
// budget, not a distance: astar.js drops any node whose cost plus remaining estimate is over the
// start's estimate + 48. With liquidCost 20 a route through three water blocks is already over it,
// and so is a long detour or a few digs. Measured over 24h on 2026-11-07: spark 2,192 noPath
// results, 2,017 of them carrying a partial path toward the goal, 1,009 after 1,000+ nodes; 130
// timeouts, all with one; spark2 1,083 / 1,026 / 187 / 95. goto() threw every one of those
// partial paths away. Now, on NoPath or Timeout, she walks the partial path to its end, the
// closest point to the goal the search reached, and searches again from there, for up to
// STEPPED_GOTO_MAX_LEGS legs while each brings her at least STEPPED_GOTO_MIN_PROGRESS closer.
// Any other rejection (the goal changed, the path was stopped: a preemptor or a caller's timeout)
// ends it at once. Each leg's search gets enough budget to take the partial path it is walking.
export const STEPPED_GOTO_MAX_LEGS = 8;
const STEPPED_GOTO_MIN_PROGRESS = 2;

// Direct request, 2026-11-11: "pathfinding needs to understand when it has to go up". Amy followed
// loot/store to generated chests underground and dug down from y=70 to y=3 two blocks a leg, then
// never got back: every route home was 90 blocks up, and she wandered the caves between two spots
// for over an hour. Digging down breaks one block per move; a step up through rock breaks three,
// each priced up to MAX_DIG_LABOR_COST (20) -- ~62 for one block of height, against the search's
// whole slack of searchRadius 48 (pathfinding.js) over the straight-line estimate. So no search
// could ever climb through rock: every one came back with a sideways cave path, or none. When the
// goal is at least CLIMB_MIN_RISE above her, rock overhead, and the search found nothing that
// climbs, the next leg is a climb instead: GoalY up to CLIMB_LEG_RISE higher, with digCost cut to
// CLIMB_DIG_COST (a pickaxe then counts for something) and a CLIMB_SEARCH_BUDGET big enough for
// CLIMB_LEG_RISE blocks of the worst case, both for that leg only. A climb search that still runs
// short is walked as far as it rose, like any other leg; climbs don't count against
// STEPPED_GOTO_MAX_LEGS, and a partial path rising less than half a climb leg gets one instead.
// Under open sky nothing changes -- a
// valley's way up is walking round, not tunnelling through the hillside.
export const CLIMB_MIN_RISE = 10;
const CLIMB_LEG_RISE = 8;
const CLIMB_DIG_COST = 1;
const CLIMB_SEARCH_BUDGET = 500; // CLIMB_LEG_RISE x (2 + 3 x MAX_DIG_LABOR_COST), + margin

function goalHeight(goal) {
  const y = goal?.y ?? goal?.pos?.y;
  return Number.isFinite(y) ? y : null;
}

// Direct request, 2026-11-27 ("if they are trapped underground, they need to dig up in a
// diagonal, creating stairs to the surface"): the goal's own horizontal position when it has
// one (GoalBlock/GoalNear and the like) -- she climbs TOWARD where she actually needs to be,
// not an arbitrary direction. GoalFollow/GoalInvert and other dynamic goals carry no fixed x/z
// of their own; climbLeg's caller falls back to her current facing for those.
function goalHorizontal(goal) {
  const x = goal?.x ?? goal?.pos?.x;
  const z = goal?.z ?? goal?.pos?.z;
  return Number.isFinite(x) && Number.isFinite(z) ? { x, z } : null;
}

function rockOverhead(bot, here, rise) {
  for (let dy = 2; dy <= rise; dy++) {
    if (bot.blockAt(here.offset(0, dy, 0))?.boundingBox === "block") return true;
  }
  return false;
}

async function climbLeg(bot, goto, goal, leg, lastResult, force = false) {
  const target = goalHeight(goal);
  const here = bot.entity.position.floored();
  const movements = bot.pathfinder.movements;
  if (target === null || target - here.y < CLIMB_MIN_RISE || !movements?.canDig) return false;
  const toY = Math.min(target, here.y + CLIMB_LEG_RISE);
  const rise = toY - here.y;
  const underRock = rockOverhead(bot, here, rise + 1);
  if (!underRock && !force) return false;
  // A pure vertical shaft (this function's own behavior before 2026-11-27) needs a real jump
  // every single block, under rock with nothing underfoot but air the moment she mistimes one --
  // a genuine staircase is the real player technique for exactly this situation instead: each
  // step is an ordinary forward-and-up move onto solid rock that was already there, never a
  // block that has to be placed, just the one cell ahead and the one above it dug for headroom
  // (mineflayer-pathfinder's own default diagonal-step-up move, already affordable at
  // CLIMB_DIG_COST below). Direction: toward the goal's own horizontal position when it has one,
  // else her current facing -- snapped to the nearest of the 8 compass directions, so the slope
  // is a clean 1-block-up-per-1-block-forward (or the diagonal equivalent), never a long, flat
  // ramp that would blow the search budget on horizontal distance instead of the climb itself.
  const horiz = goalHorizontal(goal);
  const yaw = horiz ? Math.atan2(-(horiz.x - here.x), -(horiz.z - here.z)) : bot.entity.yaw;
  const toX = here.x + Math.round(-Math.sin(yaw)) * rise;
  const toZ = here.z + Math.round(-Math.cos(yaw)) * rise;
  console.log(`[${bot.username}] pathfinder: the goal is ${target - here.y} blocks up` +
    (underRock ? ", under rock" : " -- walking round found no route") +
    ` -- leg ${leg}: climbing a staircase to (${toX}, ${toY}, ${toZ}), then searching again`);
  // Direct operator instruction, 2026-12-01 ("try both, see if one or both work") -- disabling
  // movements.allow1by1towers here was tried and torn back out. Root cause reasoning was sound
  // (confirmed against mineflayer-pathfinder's own getMoveUp, lib/movements.js:523-555: a scaffold
  // "pillar" move -- break the block above, place one underfoot, jump -- that climbs straight up
  // the SAME x,z column, cheaper than this function's own diagonal staircase step once digCost is
  // cut to CLIMB_DIG_COST below, so astar fronts the climb with a vertical pillar run before ever
  // taking the lateral step toward (toX, toZ)), but live A/B testing (both tried against the same
  // sealed-in-rock scenario) found disabling it REGRESSES the search instead of fixing execution:
  // without the pillar move's cheap shortcut, the search's branching factor explodes and it never
  // again returned a single status=success within CLIMB_SEARCH_BUDGET/thinkTimeout -- status
  // stayed partial/timeout for the full 240s scenario budget, worse than the livelock it was meant
  // to replace (that at least failed fast via the stuck-burst detector). pathfinding.js 1.9.0's
  // wedge-assist stand-aside fix, tried alongside this on the same scenario, is the one that
  // actually worked (live: zero "stuck" events, genuine y/x/z progress climbing the real
  // staircase) -- see that file's own 1.9.0 changelog for the live evidence. Left unfixed here
  // deliberately: the pillar move staying available is *why* the other fix's own A-only run
  // climbed cleanly.
  const { digCost } = movements;
  const { searchRadius } = bot.pathfinder;
  movements.digCost = Math.min(digCost, CLIMB_DIG_COST);
  if (searchRadius >= 0) bot.pathfinder.searchRadius = Math.max(searchRadius, CLIMB_SEARCH_BUDGET);
  try {
    await goto(new pathfinderPkg.goals.GoalBlock(toX, toY, toZ));
  } catch (err) {
    if (err.name !== "NoPath" && err.name !== "Timeout") throw err;
    const result = lastResult();
    const end = result?.path?.length ? result.path[result.path.length - 1] : null;
    if (end && end.y - here.y >= STEPPED_GOTO_MIN_PROGRESS) {
      if (searchRadius >= 0) bot.pathfinder.searchRadius = Math.max(bot.pathfinder.searchRadius, Math.ceil(result.cost ?? 0) + 8);
      await goto(new pathfinderPkg.goals.GoalBlock(end.x, end.y, end.z));
    }
  } finally {
    movements.digCost = digCost;
    bot.pathfinder.searchRadius = searchRadius;
  }
  return bot.entity.position.y - here.y >= STEPPED_GOTO_MIN_PROGRESS;
}

export function installSteppedGoto(bot) {
  const goto = bot.pathfinder.goto.bind(bot.pathfinder);
  let lastResult = null;
  bot.on("path_update", (results) => { lastResult = results; });
  bot.pathfinder.goto = async (goal) => {
    for (let leg = 1; ; leg++) {
      lastResult = null;
      try {
        await goto(goal);
        // mineflayer-pathfinder 2.4.5's goto() resolves on ANY search that comes back with an empty
        // path, noPath and partial included -- "as close as it gets", without a step (~25,500 such
        // results in the fleet's 48h to 2026-11-11). Callers rely on that ("mine" digs from where
        // she stands -- live: a NoPath here instead broke felling a whole trunk), so it stands,
        // except sealed in rock well under the goal, where it hid the climb below.
        if (lastResult && !lastResult.path?.length && lastResult.status !== "success" &&
            typeof goal.isEnd === "function" && !goal.isEnd(bot.entity.position.floored()) &&
            leg < STEPPED_GOTO_MAX_LEGS && await climbLeg(bot, goto, goal, leg, () => lastResult)) {
          leg--;
          continue;
        }
        return;
      } catch (err) {
        const partial = lastResult?.path;
        const partialCost = lastResult?.cost ?? 0;
        if (leg >= STEPPED_GOTO_MAX_LEGS || (err.name !== "NoPath" && err.name !== "Timeout")) throw err;
        const here = bot.entity.position.floored();
        const end = partial?.length ? partial[partial.length - 1] : null;
        // A climb doesn't use up a leg: each one gains height and they stop CLIMB_MIN_RISE short of
        // the goal. (Live: counted, two pillar legs of 2 blocks each spent the last of them at y=179.)
        if (!(end && end.y - here.y >= CLIMB_LEG_RISE / 2) && await climbLeg(bot, goto, goal, leg, () => lastResult)) {
          leg--;
          continue;
        }
        if (!end) throw err;
        const gained = goal.heuristic(here) - goal.heuristic(end);
        if (gained < STEPPED_GOTO_MIN_PROGRESS) throw err;
        console.log(`[${bot.username}] pathfinder: no whole path within the search limit (${err.name}) -- ` +
          `leg ${leg}: walking to (${end.x}, ${end.y}, ${end.z}), ${gained.toFixed(1)} closer, then searching again`);
        // The leg's own search is budgeted from its own, shorter, straight line, so the partial path
        // just found can be over it (live: 64 through the water against 52). Its budget is raised
        // to cover that path for this leg only.
        const { searchRadius } = bot.pathfinder;
        if (searchRadius >= 0) bot.pathfinder.searchRadius = Math.max(searchRadius, Math.ceil(partialCost) + 8);
        try {
          await goto(new pathfinderPkg.goals.GoalBlock(end.x, end.y, end.z));
        } catch (walkErr) {
          if (walkErr.name !== "NoPath" && walkErr.name !== "Timeout") throw walkErr;
          // Walking to even the closest reachable point also failed -- open sky's own "walk round"
          // assumption (1.7.0's header) doesn't hold for this leg. Last resort, not the default:
          // climb anyway, the same assist a sealed cave already gets (force skips the rockOverhead
          // gate), rather than fail this leg outright with no fallback left at all.
          if (!await climbLeg(bot, goto, goal, leg, () => lastResult, true)) throw walkErr;
          leg--;
        } finally {
          bot.pathfinder.searchRadius = searchRadius;
        }
      }
    }
  };
}

// Opens a closed wooden door or gate on her route once she's within DOOR_OPEN_REACH of it, without
// turning her head, at most once every DOOR_OPEN_RETRY_MS per doorway (a click that didn't take gets
// another go; one that did is left alone, since toggling again would shut it).
const DOOR_OPEN_REACH = 2.5;
const DOOR_OPEN_RETRY_MS = 1500;

export function isClosedOpenableDoorway(block) {
  return isDoorway(block) && block.name !== "iron_door" && block.getProperties?.().open === false;
}

export function installDoorOpener(bot, activateBlock, route) {
  const lastTried = new Map();
  let opening = false;
  bot.on("physicsTick", () => {
    if (opening || !route.path.length || !bot.entity || !bot.pathfinder.isMoving()) return;
    const here = bot.entity.position;
    for (const point of route.path.slice(0, 4)) {
      const cell = new Vec3(Math.floor(point.x), Math.floor(point.y), Math.floor(point.z));
      if (Math.hypot(cell.x + 0.5 - here.x, cell.z + 0.5 - here.z) > DOOR_OPEN_REACH) continue;
      const block = bot.blockAt(cell);
      if (!isClosedOpenableDoorway(block)) continue;
      const key = cell.toString();
      if (Date.now() - (lastTried.get(key) ?? 0) < DOOR_OPEN_RETRY_MS) continue;
      lastTried.set(key, Date.now());
      opening = true;
      Promise.resolve(useWithoutLooking(bot, activateBlock, block))
        .catch((err) => console.error(`[${bot.username}] couldn't open the ${block.name}: ${err.message}`))
        .finally(() => { opening = false; });
      return;
    }
  });
}

// Direct request, 2026-09-25: "make them close gates and doors behind themselves" -- an open door
// lets mobs into the base at night. Every doorway the bot stands in is remembered; once she is
// clear of it (DOOR_CLOSE_MIN from its centre) and still within reach, she shuts it if it's open,
// unless another player is close to it (don't slam it on a bot or person following her) or
// something holds doors open (herd_to_pen, leading an animal through the pen gate). Past
// DOOR_CLOSE_MAX, or a block above or below, the chance is gone and the doorway is forgotten.
const DOOR_CLOSE_MIN = 1.3;
const DOOR_CLOSE_MAX = 4;
const DOOR_CLOSE_CLEARANCE = 3;

export function isClosableDoorway(block) {
  const name = block?.name;
  if (name?.endsWith("_fence_gate")) return true;
  return !!name?.endsWith("_door") && name !== "iron_door" && block.getProperties?.().half === "lower";
}

// herd_to_pen (actions.js performAction) holds doors open while it runs; returns the release.
export function holdDoorsOpen(bot) {
  bot.doorsHeldOpen = (bot.doorsHeldOpen || 0) + 1;
  let released = false;
  return () => {
    if (!released) bot.doorsHeldOpen--;
    released = true;
  };
}

// The closer's own right-click must not turn her head: pathfinder steers by where she faces, so a
// look back at the door mid-walk turns her around. The server only checks reach, not facing, and
// activateBlock calls bot.lookAt synchronously before its first await, so it's stubbed for the call.
function useWithoutLooking(bot, activateBlock, block) {
  const lookAt = bot.lookAt;
  bot.lookAt = async () => {};
  let pending;
  try {
    pending = activateBlock(block);
  } finally {
    bot.lookAt = lookAt;
  }
  return pending;
}

export function installDoorCloser(bot, activateBlock) {
  const passed = new Map(); // "x,y,z" -> Vec3 of a doorway she stood in
  let closing = false;
  bot.on("physicsTick", () => {
    const here = bot.entity?.position;
    if (!here) return;
    const cell = bot.blockAt(here.floored());
    if (isClosableDoorway(cell)) passed.set(cell.position.toString(), cell.position);
    if (!passed.size || closing) return;
    for (const [key, pos] of passed) {
      const cx = pos.x + 0.5, cz = pos.z + 0.5;
      const away = Math.hypot(here.x - cx, here.z - cz);
      if (away > DOOR_CLOSE_MAX || Math.abs(here.y - pos.y) > 1.5 || bot.doorsHeldOpen > 0) {
        passed.delete(key);
        continue;
      }
      if (away < DOOR_CLOSE_MIN) continue; // still in or right beside the doorway
      const block = bot.blockAt(pos);
      if (!isClosableDoorway(block) || !block.getProperties().open) {
        passed.delete(key); // already shut, or gone
        continue;
      }
      const centre = new Vec3(cx, pos.y, cz);
      if (Object.values(bot.entities).some((e) => e !== bot.entity && e.type === "player" &&
          e.position.distanceTo(centre) < DOOR_CLOSE_CLEARANCE)) continue; // someone coming through
      passed.delete(key);
      closing = true;
      Promise.resolve(useWithoutLooking(bot, activateBlock, block))
        .then(() => console.log(`[${bot.username}] closed the ${block.name} behind her at ${pos}`))
        .catch((err) => console.error(`[${bot.username}] couldn't close the ${block.name}: ${err.message}`))
        .finally(() => { closing = false; });
      break;
    }
  });
}

const MAX_DIG_LABOR_COST = 20;

export class SwimMovements extends Movements {
  getBlock(pos, dx, dy, dz) {
    return applyDoorState(super.getBlock(pos, dx, dy, dz));
  }

  // Direct request, 2026-10-07: never knock a hole in a shelter. blocksCantBreak answers by block
  // TYPE, which cannot distinguish the cobblestone in a wall from the identical cobblestone in
  // the hillside behind it, and digCost answers with a number that has to serve both "go round to
  // the door" and "you may still leave a room" -- index.js §44/§47/§50 and MAX_DIG_LABOR_COST
  // above are three failed attempts at exactly that. This answers by POSITION instead, which is
  // the question actually being asked. The shell is a Set recomputed on a timer (index.js), so
  // this stays the O(1) lookup a method called thousands of times per search has to be.
  //
  // Only the search's own incidental digging is affected: a deliberate "mine"/"clear_access"
  // never consults this, so a bot that genuinely needs a wall gone still has a way to do it.
  safeToBreak(block) {
    if (block?.position && (isLivingSpaceWall(this.bot, block.position) || isPenFence(block.position))) return false;
    return super.safeToBreak(block);
  }

  getMoveDown(node, neighbors) {
    const current = this.getBlock(node, 0, 0, 0);
    if (!isWater(current)) return super.getMoveDown(node, neighbors);

    // A controlled one-block descent while already swimming -- block0.safe already excludes
    // lava/fire/cobweb (Movements' own getBlock() sets it, see its "!this.blocksToAvoid.has"
    // clause), so this can only ever descend into more water or open air, never a hazard.
    if (this.getNumEntitiesAt(node, 0, -1, 0) > 0) return;
    const block0 = this.getBlock(node, 0, -1, 0);
    if (!block0.safe) return;

    neighbors.push(new Move(node.x, node.y - 1, node.z, node.remainingBlocks, 1 + this.liquidCost));
  }

  getMoveUp(node, neighbors) {
    const block1 = this.getBlock(node, 0, 0, 0);
    if (!isWater(block1)) return super.getMoveUp(node, neighbors);

    // The other half of the same gap: this is what actually lets a bot who dove down (or fell
    // in) resurface via real pathfinding, rather than relying only on the emergency "hold jump"
    // reflex (index.js 2.29.0), which only ever fires once oxygen is already critical.
    if (this.getNumEntitiesAt(node, 0, 1, 0) > 0) return;
    const block2 = this.getBlock(node, 0, 2, 0);
    if (!block2.safe) return;

    neighbors.push(new Move(node.x, node.y + 1, node.z, node.remainingBlocks, 1 + this.liquidCost));
  }

  // See MAX_DIG_LABOR_COST's own comment above for why this exists. Deliberately a full
  // reimplementation rather than a call-super-then-adjust wrapper -- safeOrBreak fuses
  // exclusionStep/entityCost/laborCost into one returned number with no way to recover just the
  // labor-cost component afterward, and this codebase already has a direct precedent for
  // reimplementing a small vendor method wholesale (getMoveDown/getMoveUp above) rather than
  // fighting the library's own return shape. Every line before the final `cost +=` is copied
  // verbatim from mineflayer-pathfinder's own movements.js so behavior stays identical except for
  // the one clamp this override exists to add.
  safeOrBreak(block, toBreak) {
    let cost = 0;
    cost += this.exclusionStep(block);
    cost += this.getNumEntitiesAt(block.position, 0, 0, 0) * this.entityCost;
    if (block.safe) return cost;
    if (!this.safeToBreak(block)) return 100;
    toBreak.push(block.position);
    if (block.physical) cost += this.getNumEntitiesAt(block.position, 0, 1, 0) * this.entityCost;

    const tool = this.bot.pathfinder.bestHarvestTool(block);
    const enchants = (tool && tool.nbt) ? nbt.simplify(tool.nbt).Enchantments : [];
    const effects = this.bot.entity.effects;
    const digTime = block.digTime(tool ? tool.type : null, false, false, false, enchants, effects);
    const laborCost = (1 + 3 * digTime / 1000) * this.digCost;
    cost += Math.min(laborCost, MAX_DIG_LABOR_COST);
    return cost;
  }
}
