// Version: 1.11.0
//
// 1.11.0 (2026-12-02, MINECRAFT_BOTS_RESTART_PLAN.md Phase 52, direct live report "goal completions
// keep getting interrupted", operator instruction "try both"): confirmed live on Babs --
// `!smeltItem`'s own furnace approach got killed by the stuck-burst detector below
// (`Pathfinding stopped: The goal was changed before it could be completed!`), yet the IDENTICAL
// command, retried unaided 34 seconds later on the next decision tick, succeeded cleanly with no
// changes. The goal was never actually unreachable -- the detector just didn't wait long enough to
// find out, and setGoal(null) kills whatever command is in flight regardless of whose goal it is.
// Root cause of why the existing wedge assist (1.7.0/1.9.0/1.10.0) never got a chance to help
// first: live block survey showed her wedged in a diorite nook for 7+ seconds (three full ~3.5s
// library stuck-timeouts, zero net displacement), but her instantaneous velocity (0.017) sat just
// over WEDGE_VELOCITY_EPSILON (0.01) -- oscillating tick to tick rather than settling near zero, so
// the fast velocity-only check below never once read this as "wedged," not even on one tick.
// Two complementary candidates, not alternatives for the same moment (same reasoning Phase 50 gave
// for its own pair): candidate #1 catches the shape the velocity check misses; candidate #2 is a
// backstop for whatever shape candidate #1 still misses.
// Candidate #1: a second, slower companion signal alongside the existing per-tick velocity check --
// net position displacement over a WEDGE_POSITION_WINDOW_MS rolling window, the same "real (x,y,z)
// change, not just velocity" signal the stuck-burst detector below already trusts, just applied at
// physicsTick cadence so it can act fast enough to actually help before that detector's own
// multi-reset threshold ever fires. Purely additive (an OR against the existing velocity check, same
// wedgeStreak/boxedIn/singleWallBlocking gating below it, unchanged) -- every existing wedge-jump/
// wedge-wall-dig test keeps passing unmodified; this only adds a path by which a wedge the velocity
// check alone would have missed can still reach the SAME hop/dig recovery.
// Candidate #2: the stuck-burst handler itself gets exactly one try at the same hop/dig recovery on
// its 3rd consecutive "stuck" reset, before calling setGoal(null) -- not a loop, not a skip of the
// 1.5.0 guarantee (arbiter control always eventually releases): if the recovery was already tried
// this burst, or there's nothing it can do (boxed in, no single wall, not even collided
// horizontally), it falls straight through to the real abandon. Bounded to at most one extra ~3.5s
// stuck-timeout cycle of grace, never unbounded.
//
// 1.10.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 50, direct operator instruction "try
// both" on a freshly-confirmed live recurrence of the still-open mining-route livelock 1.9.0 below
// flagged but left unresolved): two candidate fixes, built together and meant to cooperate, not
// compete. Confirmed live on Babs mid-session (not a synthetic scenario): `!goToCoordinates`
// toward iron ore 15 blocks down pinned `path_update status=timeout` at exactly 1000ms, visiting
// 1000-1800+ nodes every single retry, at a frozen position, forever -- digCost was already
// correctly tuned (15, via tuneMovements -- NOT the 1.6.0 untuned-Movements regression), the route
// is just genuinely expensive to search. installSteppedGoto's own fallback then walked her into an
// undug wall with no toBreak plan behind it (a raw walk-to-point, not a found move), wedging her
// there every retry.
// Candidate #1: the fixed-1000ms thinkTimeout ceiling (chosen 2026-09-21 for an unrelated reason --
// see that assignment's own comment, an OOM/event-loop-hogging history) never adapted to how hard a
// specific search actually is. Now escalates (capped at 2.5x) for the next search only once
// consecutive timeouts land at the same frozen position -- the same signal the stuck-burst
// detector below already trusts -- and decays back to base the instant a search completes or
// position genuinely changes, so the general chunk-reload-spam exposure 1000ms exists to bound
// stays bounded; see the new code's own comment, right after the path_update diagnostic above.
// Candidate #2: the 1.7.0 hop assist can only ever clear a hop-clearable LIP; pinned against a
// single plain wall (not the fully-boxed shaft 1.9.0 below already stands aside for), a hop decays
// straight back to the same wedge forever. Digs through that single wall instead, reusing
// movements.safeToBreak() so it can never cut a shelter wall or pen fence, gated on candidate #1's
// own recent-timeout signal specifically so it can't fire mid-climbLeg (a real move already
// executing its own dig plan) -- see the new code's own comment, right after boxedIn(), for the
// full reasoning and why that gate is what keeps the two candidates from fighting each other.
// Both committed together rather than sequentially A/B'd like 1.8.0/1.9.0/swim-movements.js 1.11.0
// were: unlike those, these two address different failure moments of the SAME live incident
// (search giving up vs. execution hitting an undug wall) rather than being alternative fixes for
// one, so there's no single scenario either one alone would even get a fair test against; both
// ship behind the same recent-timeout gate, so #2 can never be the cause of a regression #1 alone
// wouldn't already have been exposed to.
//
// 1.9.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 49, direct operator instruction "try
// both, see if one or both work"): the 1.7.0 wedge assist below now stands aside when she's boxed
// in solid on all 4 cardinal sides at both foot and head height, instead of firing its vel.y=0.42
// hop unconditionally. Second of two candidate fixes tried for the same sealed-in-rock livelock
// 1.8.0 below root-caused: the assist's own trigger (collided horizontally, near-zero horizontal
// velocity, airborne) turns out to fire on essentially every tick of a vertical pillar/scaffold-up
// move too (see swim-movements.js 1.11.0 for why climbLeg's own search can produce one), not just
// a tree-root lip -- a 1-wide shaft's walls brush her hitbox on every side by construction, so the
// hop fires nearly continuously while climbing one and stomps the precise jump-then-place timing
// the pillar move needs, so the placed block never lands and the climb can't complete a single
// step. A tree-lip wedge always has at least one open cardinal side to hop into; a pillar shaft
// has none -- that's the distinguishing signature used here, cheap to check (4 cardinal
// neighbors, 2 heights) against a method called once per physics tick only while already
// suspected wedged.
//
// 1.8.0 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 48, direct operator instruction "open
// investigation"/"Go"): root-caused -- but NOT yet fixed -- the sealed-in-rock live-test timeout
// Phase 42 had flagged as a vague "pathfinder-performance condition." Two permanent diagnostics
// added first, since neither existed and both were needed to see this at all: `path_update` and
// `path_reset` now log the bot's own (x,y,z) (live evidence otherwise invisible -- a probe found
// her y frozen across 3+ seconds and dozens of search/reset cycles with nothing in the log to
// show it); a `stuck`-specific listener (same evidence-based pattern as the dig_error diagnostic
// above) logs onGround/isCollidedHorizontally/velocity/yaw plus a full 8-direction, 2-height
// solid-block survey around her the moment a "stuck" reset fires.
//
// With that in hand: she digs a 32-block climb as a pure VERTICAL SHAFT, not the staircase
// climbLeg()'s own header describes -- confirmed live, the survey shows solid stone on all 8
// horizontal neighbors at both leg and head height, the moment she sticks. The 1.7.0 wedge assist
// right below fires exactly as designed (onGround=false, isCollidedHorizontally=true, horizontal
// velocity ~0 -- its own precise trigger signature) and gives its vel.y=0.42 hop, but a vertical
// hop cannot resolve a diagonal step genuinely blocked by solid rock on both sides, the way it
// resolves a tree-root lip (that case's own hop promptly lands her on slightly higher solid
// ground; this one doesn't -- she dug through where the ground would be). Each hop decays back to
// the same near-zero state under gravity, so the wedge condition re-triggers every couple of
// ticks forever: a genuine livelock between this file's own 1.7.0 assist and climbLeg's diagonal
// staircase move, not server load, not a search-budget shortfall (the search itself finds a
// nominally valid cost-51.6 path three times over, identically, confirmed by the repeated
// `status=success` lines right before each stuck reset -- the move it hands back is what cannot
// execute from here). `node_modules/mineflayer-pathfinder/lib/movements.js`'s own
// `getMoveDiagonal()` (read directly, not assumed) does build a correct per-step toBreak list for
// a diagonal step-up, so the search's cost model isn't lying about what digging the move needs --
// why execution never gets through that list from this exact wedged, airborne state is the real
// open question, not yet confirmed against the library's own move-execution code.
//
// Not fixed here: a real fix is a design choice between at least two shapes (make the wedge assist
// recognize and stand aside for a dig-blocked case instead of a hop-clearable one, or change
// climbLeg's own staircase to a shallower grade some other way) and risks regressing the already-
// working 1.7.0 tree-lip case if done hastily -- flagged for the operator rather than guessed at
// under time pressure. The scenario still fails (`The goal was changed before it could be
// completed!`, the stuck-burst detector's own correct abandonment, not a hang) -- that detector
// worked exactly as designed throughout this investigation, it just can't make the climb succeed.
//
// 1.7.0 (2026-11-28, direct report -- "still no victory. they have not noticeably moved in
// hours"): a third land-stuck shape, worse than 1.2.0's "resting against a step" one -- a lateral
// corner/edge wedge against this world's own oak_log/oak_leaves tree terrain, confirmed live with
// a raw probe bot (reproduced within 2-3 physics ticks of holding forward near a tree). New
// physicsTick listener gated on the actual wedge signature (collided horizontally, both
// horizontal velocity components ~0, for a couple of consecutive ticks) rather than on jump being
// held, since mineflayer-pathfinder never requests jump for what it scores as a flat walk. See
// the new listener's own comment, right after 1.2.0's, for the full live evidence.
//
// 1.6.0 (2026-11-28, direct report -- "look deeper. the bots are NOT moving, even when they say
// they are"): a second, independent root cause found right after 1.5.0's own stuck-burst detector
// landed -- that detector breaks a stuck GOTO out of its deadlock, but most non-trivial moves were
// timing out before ever reaching that point. Every tuning value this file applies (canOpenDoors,
// liquidCost, entityCost, digCost, blocksCantBreak exclusions, scaffolding placement guard) was
// only ever installed on ONE Movements instance at startup -- but skills.js's own ~18 navigation
// call sites each build a brand-new, untuned `new Movements(bot)` for their own need and
// setMovements() with THAT instead, discarding every tuning for the call's duration. Untuned
// digCost defaults to 1 (the library's own value, confirmed in
// node_modules/mineflayer-pathfinder/lib/movements.js), which explodes the search's branching
// factor against any non-trivial destination -- confirmed live: `!goToCoordinates` for a 56-70
// cost route visited 1000-2400+ nodes per 1000ms search, timed out every time, never found a
// route, and the stuck-burst detector below abandoned every ~12 seconds, forever, with zero net
// movement. New exported `tuneMovements(bot, movements)` (the old inline tuning, unchanged, now
// reusable) and `exclusionBlockIds(bot)` (the blocksCantBreak scan, now cached once per process
// instead of repeated on every call). `setupPathfinding()` itself calls it on its own startup
// instance; skills.js 1.3.0 wires every one of its own call sites through it too.
//
// 1.5.0 (2026-11-28, direct report: "the bots are still not moving or doing anything useful"):
// confirmed live on Amy -- path_update status=success (nodes=6, cost=8.7) immediately followed by
// path_reset: stuck, over and over, every ~3.5s for 12+ minutes straight, real position frozen to
// two decimal places the entire window. Not the land case just below (jump was never held) or the
// swim case (never in water) -- a third, previously undiagnosed shape, but the exact same
// "'success' path immediately followed by getting stuck again... recomputing trivial routes that
// never actually complete" loop the dig_error burst-detector below already exists to break, just
// triggered by plain "stuck" instead of "dig_error," which that detector never watches. Worse than
// cosmetic: the stuck goto() never settles, so whatever performAction() call started it never
// returns and never releases arbiter control -- confirmed live, a player's Rcon command to Amy was
// refused ("DIRECT_COMMAND (priority 10) still holds it") the entire time she was deadlocked like
// this. Same fix shape as the dig_error detector: after STUCK_BURST_THRESHOLD consecutive "stuck"
// resets with under STUCK_PROGRESS_EPSILON blocks of real position change across the whole run,
// abandon the goal outright. setGoal(null) is confirmed (arbiter.js's own history: recover()'s
// retry loop used to text-match the literal "The goal was changed") to reject the in-flight
// goto() promise, which is what actually lets the stuck performAction() call return and release
// control, not just a log line. Any OTHER reset reason breaks the streak -- something genuinely
// changed, so it gets a fresh chance rather than counting toward abandonment.
//
// 1.4.1 (2026-11-27, Minecraft bots restart Phase 4): isProtectedBlockName's import moved from
// ./actions.js to ./action-vocab.js -- actions.js was archived (MINECRAFT_BOTS_RESTART_PLAN.md),
// but action-vocab.js, the file that actually defines isProtectedBlockName, turned out to be
// general safety vocabulary (protected block names, hostile mob lists, gear tiers -- no
// dependency on the archived goal engine), not goal content, and was pulled back out of the
// archive as kept infra. No behavior change, just the real source instead of a dead re-export.
//
// 1.4.0 (2026-11-27, direct instruction: "tear out the teleport fix. it's too disruptive"): the
// 1.3.0 teleport-nudge (kept as a demoted last resort alongside the new smooth jump assist) is
// gone entirely. The smooth per-tick impulse assist is now the whole land fix; a case it can't
// clear is a different, not-yet-diagnosed problem, not a reason to teleport her.
//
// 1.3.0 (2026-11-27, direct live follow-up: "why were they teleporting all the time now"): the
// land fix just below (1.2.0) was teleporting constantly -- the onGround gap turns out to fire
// on nearly every ordinary terrain step, not as a rare deadlock (51 teleports in 10 minutes
// measured live, one bot popping up a mountain instead of walking it). Replaced with a smooth
// per-tick assist that gives the exact vel.y=0.42 impulse prismarine-physics's own
// landing-triggered jump would, the moment she's blocked holding jump -- self-limiting since the
// injected impulse keeps vel.y positive through the rest of the arc.
//
// 1.2.0 (2026-11-27, direct report: "they're still standing there seemingly stuck"): two
// separate root causes found live and fixed. (1) Land: a burst of "stuck" resets on dry ground
// (not in water) nudges her up one block via an op'd chat /tp -- prismarine-physics's jump
// impulse only fires on freshly landing (onGround = isCollidedVertically && oldVelY < 0), never
// while already resting against the step she needs to climb, so holding jump alone can deadlock
// forever on an ordinary 1-block terrain rise. (2) Water (confirmed a separate, already
// long-standing issue, not the land cause): setupPathfinding() now forces sprint on while
// swimming toward a goal -- mineflayer-pathfinder's own sprint gate never considers water, so a
// slow non-sprint swim kept tripping its fixed stuck timeout even while genuinely progressing.
//
// 1.1.0 (2026-11-22, direct report: "it looks like pure chaos, with little measurable
// success" a day into the fresh world): setupPathfinding() now debounces mineflayer-
// pathfinder's own 'chunkColumnLoad' reset trigger (CHUNK_RESET_DEBOUNCE_MS) -- the specific,
// previously-unidentified frequency driver behind the astar.js promise-backlog leak run-bot.sh
// has tracked since September. See the new code's own header for the confirmed mechanism.
//
// 1.0.0 (2026-11-10) -- split out of index.js (2.138.0) unchanged: the bot's pathfinder setup --
// SwimMovements and its costs (liquid, entity, dig), the blocks it may never break, the
// scaffolding guard, door support and stepped goto, the search limits (searchRadius,
// thinkTimeout, tickTimeout), and the path_update/path_reset diagnostics with the dig_error
// burst guard. Its own file, under the self-repair pipeline's 40000-char whole-file limit, so a
// pathfinding fix can be generated against it; index.js (585k chars) never could be.
//
// setupPathfinding() runs once, from index.js's spawn handler, before the bot's first path
// search, and returns the shared SwimMovements instance it installed.

import { Vec3 } from "vec3";
import { SwimMovements, installDoorSupport, installSteppedGoto } from "./swim-movements.js";
import { isProtectedBlockName } from "./action-vocab.js";
import { wouldBlockAccess } from "./shelter.js";

// Cached across every call in this process: bot.registry doesn't change at runtime for a given
// server version, and this loop walks the full block registry (1000+ ids) -- computed once at
// startup for setupPathfinding()'s own instance, it would otherwise re-walk the whole registry on
// every single one of skills.js's ~18 tuneMovements() calls per bot per minute.
let cachedExclusionIds = null;
function exclusionBlockIds(bot) {
  if (cachedExclusionIds) return cachedExclusionIds;
  const ids = new Set();
  for (const block of bot.registry.blocksArray) {
    // Direct request, 2026-09-08 ("before they dig or destroy a block, they should make sure it
    // is not a functional block like a bed or a furnace... or any other form of crafted item or
    // block"). Confirmed against mineflayer-pathfinder's own movements.js source: its default
    // blocksCantBreak only ever protects chests and non-diggable blocks (bedrock etc.) from being
    // auto-dug through while routing around an obstacle -- a furnace, bed, or bookshelf sitting in
    // a bot's way is "diggable" by that library's own definition and gets bulldozed exactly like
    // stone would. Adds every real functional/crafted block (isProtectedBlockName()) to
    // blocksCantBreak, so this holds regardless of WHY the pathfinder wanted to dig, not just for
    // one action's own deliberate target check.
    //
    // Direct live report, 2026-09-21 ("group of bots standing in the open, not moving or running,
    // being actively attacked -- automation failure"), traced back to the same day's own
    // MAX_DIG_LABOR_COST fix (swim-movements.js 1.1.0, added to solve the wall-vs-door regression
    // below): it flattens laborCost for EVERY diggable block down to the same ceiling regardless
    // of actual hardness, so netherite_block/obsidian (a REAL 75-second dig even well-tooled) read
    // as identically "cheap" as a plank wall, and pathfinder kept choosing routes through them,
    // starting the dig, getting interrupted by some other periodic check, and recomputing the
    // identical "cheap" route into the identical abort, forever -- exactly what "standing still
    // while being hit" looks like from outside. The right fix isn't lowering the cap back down
    // (reopens the wall-vs-door regression) -- it's excluding blocks no reasonable cost tuning
    // should ever call "cheap." HARDNESS_THRESHOLD=10 is a wide, deliberately conservative gap:
    // every normal terrain/building material this fleet builds with or digs through tops out at
    // hardness 5 (iron_block, diamond_block, coal_block) or well under (stone 1.5, deepslate 3) --
    // obsidian/netherite_block/ancient_debris/crying_obsidian/respawn_anchor all sit at 30-50, a
    // clean, wide separation with nothing real in between. Deliberately excluded from
    // isProtectedBlockName() (which also drives "mine"'s own deliberate-target refusal) rather
    // than added there -- a bot deliberately choosing to reclaim a stored netherite/diamond/iron
    // block should still be able to via "mine"; this only stops pathfinder from treating one as an
    // incidental shortcut while routing to somewhere else entirely.
    const HARDNESS_THRESHOLD = 10;
    if (isProtectedBlockName(block.name) || (typeof block.hardness === "number" && block.hardness >= HARDNESS_THRESHOLD)) {
      ids.add(block.id);
    }
  }
  cachedExclusionIds = ids;
  return ids;
}

/**
 * Applies this project's own hard-won movement tuning to `movements` (canOpenDoors, liquid/entity/
 * dig cost, the blocksCantBreak exclusions above, scaffolding-placement guarding) and returns it.
 *
 * Direct finding, 2026-11-28 ("they still claim things that are not possible, as they are not
 * moving in world"): setupPathfinding() applied all of this to ONE instance at startup and
 * installed it as the bot's default via bot.pathfinder.setMovements(movements) -- but skills.js's
 * own ~18 navigation call sites (goToGoal, goToPosition, goToPlayer, followPlayer, attack,
 * collectBlock's manual retry, placeBlock, pickupNearbyItems, ...) each build a brand-new
 * `new Movements(bot)` for their own specific need and call setMovements() with THAT instead,
 * silently discarding every one of these tunings for the duration of that call. A bare, untuned
 * Movements has digCost=1 (mineflayer-pathfinder's own library default, confirmed in
 * node_modules/mineflayer-pathfinder/lib/movements.js) -- against any non-trivial destination the
 * search considers digging through nearly anything as cheap as walking around it, exploding the
 * branching factor into thousands of visited nodes within goToGoal()'s own 1000ms getPathTo
 * budget and timing out without ever finding a route. Confirmed live on dgx-spark: Babs issuing
 * `!goToCoordinates(28,70,-14,1)` for iron ore produced repeated `path_update status=timeout`
 * (1000-2400+ visited nodes each attempt) and zero net movement, cycling through the stuck-burst
 * detector's 3-strikes abandon every ~12 seconds, forever -- the model narrates an action, the
 * command "runs," and nothing physically moves. Exported so skills.js can apply this SAME
 * baseline to its own fresh instances before layering its own narrower overrides (e.g. a lower
 * digCost for an explicitly non-destructive attempt, or canDig=false for a no-dig item pickup) on
 * top, instead of starting from the library's bare, untuned defaults every time.
 */
export function tuneMovements(bot, movements) {
  // mineflayer-pathfinder defaults canOpenDoors to false, with its own comment: "Causes
  // issues. Probably due to none paper servers." Direct report: bots navigate badly around
  // doors, ladders, and stairs -- doors are the one of those three with a known, named,
  // library-level default working against them. Worth enabling now that this fleet runs a
  // mature, well-supported version (1.21.11) rather than trusting a comment of unknown
  // vintage -- if it turns out to genuinely misbehave here, that's diagnosable from the
  // path_update logging below, not a reason to leave it off untested.
  movements.canOpenDoors = true;
  // Real incident tonight: Amy drowned repeatedly because her death spot (and separately, a bed
  // she'd used) sat right at open water, and every path back to either simply waded straight
  // through. Confirmed against mineflayer-pathfinder's own astar.js: liquidCost (default 1, the
  // same as a normal step) adds to a node's cost when it's inside a liquid -- barely a
  // deterrent. Raised well above a typical land route's cost so pathfinder strongly prefers dry
  // ground when one exists within its search radius, while still leaving water crossable (just
  // deprioritized) when it's genuinely the only way through -- not banned outright, since that
  // would strand her at any water-crossed goal with no alternative route.
  movements.liquidCost = 20;
  // Direct request, 2026-09-21 ("re-evaluate the entire defense scheme"), root-caused from a live
  // mass-death incident (5 bots died within ~90 seconds, several repeatedly): most of the fleet
  // sleeps in one small shared area, and a live log sweep during the incident showed constant
  // `path_reset: stuck` for whichever bots were packed in tightest -- a "success" path immediately
  // followed by getting stuck again a few seconds later, over and over, recomputing trivial 1-3
  // node routes that never actually complete. mineflayer-pathfinder's own entityCost (default 1,
  // the SAME magnitude as a single walk step) barely discourages routing through a square another
  // bot is standing in or near -- with 7-9 entities packed into a tight space, nearly every route
  // touches at least one occupied square, and Minecraft's own real collision (unlike the search's
  // cost model) can make that square genuinely unreachable at execution time even though the plan
  // said "success," triggering the stuck-detection/recompute loop seen live. Raised well above a
  // plain step's cost, same "strongly prefer, don't forbid" reasoning as liquidCost/digCost --
  // encourages routing AROUND a crowd instead of through it whenever an alternative exists, while
  // still leaving a genuinely crowd-only route possible rather than refusing to move at all.
  movements.entityCost = 8;
  // Direct report, 2026-09-21 ("they still destroy walls instead of using doors"). A real,
  // distinct gap from the door-protection fix just below this comment: doors/trapdoors/fence
  // gates are already protected from being dug through outright (blocksCantBreak), but an
  // ORDINARY wall block -- stone, planks, whatever the building is actually made of -- is not,
  // rightly so in general (she needs to be able to dig through genuine terrain obstructions).
  // The problem is cost, not permission: confirmed against this same astar.js-fed cost formula
  // liquidCost already tunes -- digCost (default 1) multiplies straight into a node's cost, and
  // for anything quick to break (planks, dirt) that's often cheaper than detouring around a
  // building to its actual door, so pathfinder happily punches a new hole instead. Raised well
  // above a typical walking route's cost, same "strongly prefer, don't forbid" reasoning as
  // liquidCost above -- she'll still dig through a genuine dead end with no path around it, just
  // never again as a shortcut past a door that was right there.
  //
  // Direct live follow-up, 2026-09-21 ("they can't get out of the home"): the original value here
  // (30) was a real, self-inflicted regression, not a tuning nitpick -- confirmed live via
  // astar.js's own maxCost ceiling (this.maxCost = startNode.h + searchRadius, and any node whose
  // cost exceeds it gets PRUNED from the search entirely, not just deprioritized). With
  // searchRadius fixed at 48 (below) and a nearby goal's own heuristic near zero, the entire
  // search budget for a short local trip is only ~48-58 -- and laborCost = (1 + 3*digTime/1000) *
  // digCost means a SINGLE dig on an ordinary block at digCost 30 could cost 40-120+ on its own,
  // consuming the whole budget in one step and turning "expensive but valid path" into a hard
  // noPath. Confirmed live: 7 bots crammed into one small shelter, one bot alone logging 239
  // noPath results in 2 hours, zero successful travel the entire window. Lowered to 5, which
  // fixed that crisis -- but reopened the ORIGINAL one it was chasing: direct report, again,
  // "they are back to digging through the wall instead of opening the door."
  //
  // Direct live follow-up, same day: confirmed by measuring real block.digTime() values (the
  // same call movements.js's own cost formula makes) that digCost alone can never satisfy both
  // reports at once. digTime for the identical block varies over 100x by tool: cobblestone
  // measured 100ms with a netherite pickaxe + efficiency 5 (common gear in this fleet) vs 10000ms
  // with no tool. At digCost 5, the well-tooled case costs barely more than a plain walk step
  // (~6.5) -- nowhere near enough to prefer a door a few blocks out of the way, exactly the
  // regression just reported. Raising digCost enough to fix that (~15, chosen below) makes the
  // untooled case cost 400+ again, recreating the exact pruning crisis this value was just
  // lowered to fix. SwimMovements now caps the per-block labor-cost contribution directly
  // (MAX_DIG_LABOR_COST, swim-movements.js 1.1.0) so raising digCost back up is finally safe --
  // see that file's own comment for the full reasoning.
  movements.digCost = 15;
  // blocksCantBreak exclusions (protected/functional blocks, hardness-based) -- see
  // exclusionBlockIds()'s own comment above for the full reasoning behind each.
  for (const id of exclusionBlockIds(bot)) movements.blocksCantBreak.add(id);
  // Direct request, 2026-10-07 ("never place a block that will impede access to a chest or bed or
  // door"). The actions.js placement sites are the deliberate half; this is the incidental one --
  // pathfinder's own scaffolding mechanic places a block to bridge a gap or pillar up, chosen by
  // the search with no idea what sits next to it, and it has already been caught consuming
  // inventory mid-travel (see §"a real one observed live" above). exclusionAreasPlace is
  // mineflayer-pathfinder's own documented hook for exactly this: a function per candidate
  // placement returning a cost, where >= 100 excludes it outright. Guarded rather than assumed --
  // this process must not fail to spawn over a vendor property that moved, and a missing hook
  // leaves only the scaffolding path uncovered, not any of the deliberate ones. (The "no hook"
  // diagnostic log lives in setupPathfinding() itself, once at startup -- not here, where it
  // would otherwise fire on every one of skills.js's many calls per bot per minute.)
  if (Array.isArray(movements.exclusionAreasPlace)) {
    movements.exclusionAreasPlace.push((block) => (block?.position && wouldBlockAccess(bot, block.position) ? 100 : 0));
  }
  return movements;
}

export function setupPathfinding(bot, { username: USERNAME }) {
  // SwimMovements (swim-movements.js): stock Movements can walk across open water at a
  // constant Y-level but can never change depth once already in it -- see that file's own
  // comment for the confirmed library gap this closes (water crossings only, lava unaffected).
  const movements = tuneMovements(bot, new SwimMovements(bot));
  if (!Array.isArray(movements.exclusionAreasPlace)) {
    console.log(`[${USERNAME}] pathfinder has no exclusionAreasPlace -- scaffolding placements are unguarded`);
  }
  bot.pathfinder.setMovements(movements);
  installDoorSupport(bot); // swim-movements.js: doorway waypoints, never shut an open door
  installSteppedGoto(bot); // swim-movements.js: past the search limit, walk the partial path and search again
  // Real bug found live 2026-09-11 (direct report: "what's wrong with the bots now" -> repeated
  // "self-defense result: gave up on the fight -- took too long" against drowned specifically).
  // Confirmed by reading mineflayer-pvp's own source (lib/PVP.js, already read in full for the
  // 1.42.0 attack-resolution fix): its constructor builds its OWN separate, generic
  // `this.movements = new Movements(bot, mcData)`, and attack() calls
  // `pathfinder.setMovements(this.movements)` on every single invocation -- silently swapping the
  // bot's own swim-aware `movements` (set just above) back out for stock Movements, which "can
  // walk across open water but can never change depth once already in it" (swim-movements.js's
  // own header). A drowned mob living underwater was therefore never actually reachable during
  // "attack" specifically -- explains why this pattern never showed up against zombies/
  // skeletons/creepers, only drowned. Pointing bot.pvp's own movements reference at the SAME
  // SwimMovements instance makes every future attack() call re-apply the correct one.
  bot.pvp.movements = movements;

  // Real bug found live 2026-09-13 (direct report: 24h of logs show bots "can't use doors" and
  // are "generally ineffective even during the daytime when there are no monsters nearby").
  // canOpenDoors was already enabled above (2026-09-07) -- so the ORIGINAL claim just above this
  // comment ("every other action already used the correct swim-aware movements the whole time")
  // was simply wrong, never actually verified against every plugin. Confirmed by reading
  // mineflayer-collectblock's own source (lib/CollectBlock.js): its constructor builds the EXACT
  // same kind of separate, generic `this.movements = new Movements(bot)` mineflayer-pvp's own
  // fix just above already had to work around, and collect() -- called by both "mine" and
  // "explore," almost certainly the two most common daytime actions this fleet runs -- calls
  // `this.bot.pathfinder.setMovements(this.movements)` on EVERY SINGLE invocation. That silently
  // swapped the bot's own correctly-configured `movements` (canOpenDoors, swim-awareness,
  // blocksCantBreak) back out for a stock, unconfigured instance for the full duration of every
  // mining/exploring trip -- explaining doors specifically (undone every time a mining trip
  // crossed one) and plausibly a real share of the broader "ineffective" pattern (bulldozing
  // through functional blocks, refusing water crossings) during the single most common daytime
  // activity. Same fix shape as bot.pvp.movements just above: point collectBlock's own reference
  // at the SAME SwimMovements instance so every future collect() call re-applies the correct one.
  bot.collectBlock.movements = movements;

  // Direct follow-up to "what other logic enhancements are available" -> cave-pathfinding cap:
  // real evidence from tonight's own OOM crashes (hermes-minecraft-triage.py's own log) traced
  // to bot.pathfinder.searchRadius's DEFAULT VALUE OF -1 (confirmed in mineflayer-pathfinder's
  // own index.js/astar.js) -- "don't limit the search area" at all. thinkTimeout (default 5000ms)
  // only bounds wall-clock time, not how many node objects get allocated within that window --
  // in complex cave terrain, that was enough to hit 25,000+ visited nodes and exhaust the V8
  // heap before the timeout even fired.
  //
  // Lowered from 128 to 48, 2026-09-07 (chasing the same all-day recurring OOM the coder/coder2
  // triage service kept flagging): 128 bounded any ONE search, but not how OFTEN a search
  // reruns. Confirmed against mineflayer-pvp's own source: attack() sets a DYNAMIC GoalFollow
  // (pathfinder.setGoal(goal, true)) to chase its target, and mineflayer-pathfinder's own tick
  // loop calls resetPath('goal_moved') -- discarding the current search and starting a fresh one
  // -- every time stateGoal.hasChanged() is true, with no debounce of its own. Against an
  // erratically-flying target (a phantom, live evidence: 419 path_update lines in under 30
  // seconds fighting one, "goal_moved" the single largest reason), that's a fresh full search
  // firing on nearly every tick, each one visiting well into the thousands of nodes within the
  // old 128-block radius -- allocation pressure high enough to exhaust the heap in under a
  // minute even though each individual search was, technically, bounded. 48 still gives real
  // headroom over every real target distance this codebase asks for outside combat (mine/loot/
  // smelt/wander are all well under 64 blocks, and combat pursuit only ever needs to close a
  // much shorter gap than that) while directly cutting the cost of each of those rapid-fire
  // recomputes, since the recompute FREQUENCY itself isn't something this codebase can bound
  // without patching mineflayer-pvp/mineflayer-pathfinder directly.
  bot.pathfinder.searchRadius = 48;

  // Direct request, 2026-09-07 ("check the Firmament coder logs... yes... yes" -- three rounds
  // deep into the same all-day OOM). A real heap snapshot (--heapsnapshot-near-heap-limit, taken
  // automatically right before an actual crash) showed the dominant memory cost wasn't
  // pathfinding nodes at all -- it was ~2.5M V8 Context objects, ~1M Generators, ~1M Promises,
  // and 514,115 EACH of closures literally named step/fulfilled/rejected/adopt (the compiled
  // TypeScript `__awaiter` helper used by mineflayer-collectblock/-tool/-pvp). Tracing their
  // retainers confirmed they're rooted via (Stack roots)/(GC roots) -- genuinely PENDING
  // promises that never settled, not simply forgotten references. Root cause, confirmed against
  // astar.js's own compute(): it's a fully synchronous `while` loop, checked against elapsed
  // time only at the top of each iteration, bounded by tickTimeout (default 40ms per chunk) and
  // thinkTimeout (default 5000ms total ceiling) -- meaning a single hard search can legitimately
  // hog Node's single-threaded event loop in ~40ms synchronous chunks for up to 5 STRAIGHT
  // SECONDS, with negligible time handed back in between (live evidence matches exactly: 28
  // consecutive path_update lines each ~40-50ms apart, zero gap). While starved like that,
  // nothing else -- Buzz polling, Matrix, incoming Minecraft packets, any already-resolved
  // promise's own .then() -- gets a turn, so anything scheduled during that window piles up
  // unsettled. Repeated searches (goal_moved/block_updated kept re-triggering fresh ones) could
  // hit this ceiling over and over. Lowered thinkTimeout to 1000ms (real searches this codebase
  // asks for complete in well under 100ms per the very same live evidence; only the pathological
  // cases were ever hitting the old 5000ms ceiling) and tickTimeout to 20ms (smaller synchronous
  // chunks, more frequent opportunities for the event loop to interleave other work between
  // them) to bound the worst case far short of where it was.
  bot.pathfinder.thinkTimeout = 1000;
  bot.pathfinder.tickTimeout = 20;

  // Direct report, 2026-11-22 ("re-init the world... it looks like pure chaos, with little
  // measurable success"): a day into the fresh world, several bots were OOM-crashing 10-17x/day
  // (Dale 17, Babs 12, Wade 10) -- this run-bot.sh's own header has tracked the SAME promise-
  // backlog leak since September as "architectural... needs chunking searches to actually
  // yield." Chunking already exists (thinkTimeout/tickTimeout above); what was never addressed
  // is FREQUENCY. Confirmed against mineflayer-pathfinder 2.4.5's own index.js: its
  // 'chunkColumnLoad' handler calls resetPath('chunk_loaded') -- throwing away the current
  // search's progress and starting a fresh, fully-synchronous compute() burst -- whenever a
  // newly-loaded chunk is merely ADJACENT to one the current search has already visited, with no
  // debounce of its own (the exact "recompute FREQUENCY isn't something this codebase can bound
  // without patching mineflayer-pathfinder directly" gap this file's own searchRadius comment
  // already named). Walking through previously-explored terrain near an established base almost
  // never re-triggers this (every nearby chunk is already loaded); walking through brand-new
  // terrain -- exactly what 9 bots do nonstop for their first day in a fresh world -- re-
  // triggers it on nearly every step. Debounced here, in OUR OWN code, rather than patched into
  // the vendored library file (which a future `npm install` would silently discard): the
  // plugin's own listener still runs, just not more often than CHUNK_RESET_DEBOUNCE_MS apart --
  // a skipped reset costs nothing but following a slightly stale path for a few more ticks,
  // which the search's own ongoing extension (compute() keeps growing the SAME path otherwise)
  // already tolerates. Deliberately conservative: only engages if there's exactly the one
  // listener mineflayer-pathfinder itself registers (confirmed live: none of
  // mineflayer-collectblock/-pvp/-tool listen for this event either) -- any other count means
  // this assumption no longer holds, so it leaves the plugin's own behavior untouched rather
  // than guess.
  const CHUNK_RESET_DEBOUNCE_MS = 500;
  const chunkLoadListeners = bot.listeners("chunkColumnLoad");
  if (chunkLoadListeners.length === 1) {
    const [originalChunkColumnLoad] = chunkLoadListeners;
    bot.removeListener("chunkColumnLoad", originalChunkColumnLoad);
    let lastChunkResetAt = 0;
    bot.on("chunkColumnLoad", (chunk) => {
      const now = Date.now();
      if (now - lastChunkResetAt < CHUNK_RESET_DEBOUNCE_MS) return;
      lastChunkResetAt = now;
      originalChunkColumnLoad(chunk);
    });
  } else {
    console.error(`[${USERNAME}] pathfinding: expected exactly one chunkColumnLoad listener, ` +
      `found ${chunkLoadListeners.length} -- skipping the chunk-load reset debounce`);
  }

  // Real-data visibility into navigation, not a guess: astar's own result status
  // ('success'/'partial'/'noPath'/'timeout') for every path (re)computation, so a bad
  // goto/follow (doors, ladders, stairs -- direct report, 2026-09-06) can be diagnosed from
  // what pathfinder itself actually concluded, the same evidence-based approach that found
  // every other real bug this build. Kept permanently, not stripped after one use --
  // correctness/diagnosability over minimizing log volume, per direct instruction.
  // Direct request, 2026-12-01, found investigating the sealed-in-rock live-test timeout: cost/
  // nodes/time alone couldn't tell a bot genuinely inching toward a climb goal apart from one
  // stuck replanning in place -- a live probe found her y unchanged across 3+ seconds and
  // dozens of path_update/path_reset lines, invisible without her own position right there in
  // the same log line. Kept permanently alongside the rest of this block, same reasoning as
  // the comment above it.
  const pos3 = () => {
    const p = bot.entity?.position;
    return p ? `(${p.x.toFixed(2)},${p.y.toFixed(2)},${p.z.toFixed(2)})` : "(?,?,?)";
  };
  let lastPathToBreak = null;
  bot.on("path_update", (r) => {
    console.log(`[${USERNAME}] path_update status=${r.status} nodes=${r.path?.length ?? 0} ` +
                `visited=${r.visitedNodes ?? "?"} cost=${r.cost?.toFixed?.(1) ?? "?"} ` +
                `time=${r.time?.toFixed?.(0) ?? "?"}ms pos=${pos3()}`);
    lastPathToBreak = r.path && r.path.length ? r.path[0].toBreak : null;
  });
  bot.on("goal_reached", () => console.log(`[${USERNAME}] goal_reached`));

  // Direct operator instruction, 2026-12-01 ("try both, see if one or both work") -- candidate fix
  // #1 for the still-open mining-route livelock this file's own 1.9.0 header flagged but left
  // unresolved. Confirmed live on Babs: a genuinely dig-heavy route (ore 15 blocks down, digCost
  // already correctly tuned at 15 -- not the 1.6.0 untuned-Movements regression) pinned
  // `path_update status=timeout` at exactly 1000ms, over and over, at a frozen position -- the
  // search never once gets the extra budget a hard route needs, because the fixed 1000ms ceiling
  // (chosen for an unrelated reason -- see thinkTimeout's own assignment below, the 2026-09-21
  // OOM/event-loop history) never adapts to how hard a specific search actually is. Escalates
  // thinkTimeout for the next search only, and only once consecutive timeouts land at essentially
  // the same spot -- the same frozen-position signal the stuck-burst detector below already
  // trusts -- decaying back to the base the instant a search actually completes (any status other
  // than timeout) or real position change shows up. Keeps the rare, genuinely-stuck case bounded
  // (capped at 2.5x, not unbounded) without reopening the general chunk-reload-spam exposure the
  // fixed 1000ms ceiling exists to bound -- this only ever escalates for a position that hasn't
  // moved, which ordinary chunk-reload resets (elsewhere, bot still walking) don't produce.
  const THINK_TIMEOUT_BASE = bot.pathfinder.thinkTimeout ?? 1000;
  const THINK_TIMEOUT_STEP = 750;
  const THINK_TIMEOUT_MAX = 2500;
  const TIMEOUT_ESCALATE_PROGRESS_EPSILON = 1.0;
  let lastTimeoutPos = null;
  let lastTimeoutAt = 0;
  bot.on("path_update", (r) => {
    if (r.status !== "timeout") {
      lastTimeoutPos = null;
      if (bot.pathfinder.thinkTimeout !== THINK_TIMEOUT_BASE) bot.pathfinder.thinkTimeout = THINK_TIMEOUT_BASE;
      return;
    }
    lastTimeoutAt = Date.now();
    const pos = bot.entity?.position;
    if (pos && lastTimeoutPos && lastTimeoutPos.distanceTo(pos) < TIMEOUT_ESCALATE_PROGRESS_EPSILON) {
      const next = Math.min(THINK_TIMEOUT_MAX, bot.pathfinder.thinkTimeout + THINK_TIMEOUT_STEP);
      if (next !== bot.pathfinder.thinkTimeout) {
        bot.pathfinder.thinkTimeout = next;
        console.log(`[${USERNAME}] pathfinder: repeated timeout with no real progress -- raising ` +
                    `thinkTimeout to ${next}ms`);
      }
    }
    if (pos) lastTimeoutPos = new Vec3(pos.x, pos.y, pos.z);
  });

  // Live diagnostic added alongside the burst detector below, 2026-09-21: mineflayer-pathfinder
  // discards the REAL reason bot.dig() rejected (`.catch(_ignoreError => resetPath('dig_error'))`
  // -- see the burst-detector comment just below), so which block and why has been pure
  // speculation ("a teammate's hitbox in the way" was the leading guess, not a confirmed cause).
  // This logs the actual target block (type, position, distance) plus every other bot within 3
  // blocks of it the moment a dig_error fires, straight from `path_update`'s own `toBreak` list
  // (captured just above) -- enough to confirm or rule out the crowding theory, or surface
  // something else entirely (wrong tool, block already gone, out of reach) from real evidence
  // instead of another guess.
  bot.on("path_reset", (reason) => {
    if (reason !== "dig_error" || !lastPathToBreak || !lastPathToBreak.length) return;
    const pos = lastPathToBreak[0];
    const block = bot.blockAt(new Vec3(pos.x, pos.y, pos.z));
    const dist = bot.entity.position.distanceTo(pos);
    const nearby = Object.values(bot.entities)
      .filter((e) => e !== bot.entity && e.position && e.position.distanceTo(pos) < 3)
      .map((e) => `${e.username || e.name}@${e.position.distanceTo(pos).toFixed(1)}`);
    console.log(`[${USERNAME}] dig_error target: ${block?.name ?? "?"} at (${pos.x},${pos.y},` +
                `${pos.z}) dist=${dist.toFixed(2)} nearbyEntities=[${nearby.join(", ")}]`);
  });

  // Direct live follow-up ("they can't get out of the home"), 2026-09-21: §47's digCost fix
  // (30->5) made a real path findable again where the search cost ceiling had previously
  // pruned it outright -- confirmed live, Luke's own path_update went from permanent noPath to
  // status=success cost=24.5. But finding the path isn't the same as walking it: mineflayer-
  // pathfinder's own move-execution code (index.js: `bot.dig(block, true).catch(_ignoreError =>
  // resetPath('dig_error'))`) SWALLOWS whatever the real dig failure was and just tears the
  // path down -- with nothing about the world having changed, the very next tick recomputes the
  // IDENTICAL path and hits the IDENTICAL dig failure again. Live evidence matches exactly:
  // Luke logged the same path_update status=success/cost=24.5 dozens of times within about one
  // second, each immediately followed by path_reset: dig_error, a true infinite tight loop (not
  // merely slow -- ACTION_TIMEOUT_MS would eventually cut off any ONE attempt, but the very next
  // attempt just re-enters the same trap, so functionally she never leaves). §42 already solved
  // this exact failure shape once, but only for "flee" (disabling canDig for that one action's
  // own goto before it runs) -- gohome and every other pathfinder.goto() call site never got the
  // same protection, so any of them can fall into it whenever their found route happens to
  // require a dig that keeps failing. The real per-block reason is invisible to us (the plugin
  // discards it), but with 7 bots packed into one ~2x5 shelter, a teammate's own hitbox blocking
  // line of sight to the target block is the leading suspect -- not that it matters: this
  // defends against the SYMPTOM regardless of cause, the same pragmatic choice digCost/liquidCost
  // already made. Fix: watch for a burst of dig_error resets in a short window and temporarily
  // force canDig off so the very next recompute is walk-only -- a real building hit by this
  // almost always still has a door-based route, which is exactly what direct reports have asked
  // for over digging anyway. Restore is timestamp-gated (only fires if nothing re-armed a longer
  // suppression since) so it can't race a newer burst's own restore.
  const DIG_ERROR_BURST_THRESHOLD = 4;
  const DIG_ERROR_BURST_WINDOW_MS = 3000;
  const DIG_DISABLE_COOLDOWN_MS = 15000;
  let digErrorTimestamps = [];
  let digSuppressedUntil = 0;
  bot.on("path_reset", (reason) => {
    console.log(`[${USERNAME}] path_reset: ${reason} pos=${pos3()}`);
    if (reason !== "dig_error") return;
    const now = Date.now();
    digErrorTimestamps.push(now);
    digErrorTimestamps = digErrorTimestamps.filter((t) => now - t < DIG_ERROR_BURST_WINDOW_MS);
    if (digErrorTimestamps.length < DIG_ERROR_BURST_THRESHOLD) return;
    digErrorTimestamps = [];
    digSuppressedUntil = now + DIG_DISABLE_COOLDOWN_MS;
    if (movements.canDig) {
      console.log(`[${USERNAME}] dig_error burst -- forcing walk-only pathing for ` +
                  `${DIG_DISABLE_COOLDOWN_MS}ms`);
      movements.canDig = false;
    }
    setTimeout(() => {
      if (Date.now() >= digSuppressedUntil) movements.canDig = true;
    }, DIG_DISABLE_COOLDOWN_MS);
  });
  // Direct report, 2026-11-27 ("they're still standing there seemingly stuck" -- the LAND half,
  // confirmed by direct instruction to be a SEPARATE cause from the swim fix just below): live
  // DEBUG_PHYSICS data (MC_DEBUG_PHYSICS=true, index.js) caught both bots frozen on plain dry
  // ground (fern/short_grass over ordinary dirt -- confirmed by block name, no water, no cliff,
  // no other entity nearby) with forward+jump held every tick and a real goal needing a full
  // 1-block rise -- exactly the "hillside... each elevation change was one block" terrain from
  // the very first report. Confirmed against prismarine-physics's own source
  // (node_modules/prismarine-physics/index.js): the jump impulse that actually launches her
  // (vel.y = 0.42) only ever fires `else if (entity.onGround && entity.jumpTicks === 0)`, and
  // onGround itself is computed as `entity.isCollidedVertically && oldVelY < 0` -- true only on
  // the tick she's freshly LANDING from a fall, not while already at rest pressed against the
  // step she needs to climb. Holding jump (what mineflayer-pathfinder's own monitorMovement
  // does) never re-triggers that transition once she's settled into this resting state.
  //
  // First fix shipped here teleported her up a block the moment a burst of "stuck" resets
  // happened. Direct live follow-up ("why were they teleporting all the time now") found that
  // was the wrong shape: this onGround gap turns out to fire on very nearly EVERY ordinary
  // 1-block terrain step, not as a rare deadlock -- climbing one real hill triggered dozens of
  // teleports in a row (measured live: one bot, 51 in 10 minutes, visibly popping up a mountain
  // instead of walking it). The actual fix belongs at the same place the library's own impulse
  // would have fired: give her that exact vel.y=0.42 directly, the moment she's holding jump,
  // genuinely not airborne (vel.y already <= 0, not mid-arc from a real launch) and not
  // onGround -- every tick this is naturally self-limiting, since the injected impulse itself
  // makes vel.y positive for the next several ticks (a normal jump arc), so it can't re-fire
  // until she's falling again. Looks like ordinary jumping, not a teleport, because it IS the
  // same mechanic a landing-triggered jump already uses -- just applied where this resting case
  // needs it. A demoted, last-resort teleport nudge was tried alongside this and torn back out
  // on direct instruction ("too disruptive") -- this smooth assist is the whole fix now; a case
  // it genuinely can't clear is a different, not-yet-diagnosed problem, not a reason to teleport.
  bot.on("physicsTick", () => {
    if (bot.entity?.isInWater || !bot.pathfinder?.isMoving?.() || !bot.getControlState("jump")) return;
    if (bot.entity?.onGround || !bot.entity?.velocity || bot.entity.velocity.y > 0) return;
    bot.entity.velocity.y = 0.42;
  });
  // Direct report, 2026-11-28 ("still no victory, they have not noticeably moved in hours"): a
  // third, more severe land case than 1.2.0's own "resting against a step" one just above, caught
  // live with a raw probe bot (no pathfinder, no plugins, nothing but forward+sprint+jump control
  // states) in this world's own leaf/log tree terrain -- isCollidedHorizontally flips true and
  // velocity.x/z both collapse to ~0 within 2-3 ticks (under 150ms) of walking toward an oak_log
  // trunk or an oak_leaves block's corner, and she stays wedged there, frozen to 3 decimal places,
  // for the rest of the run (280+ ticks measured, 14+ seconds, well past this file's own triage
  // log showing the identical shape recurring 37000+ times over two days). The 1.2.0 assist just
  // above cannot reach this case at all: its own gate requires jump to be HELD, but
  // mineflayer-pathfinder never requests jump for what it thinks is a flat, same-height walk (the
  // real-world bots' own DEBUG_PHYSICS confirmed jump=false throughout) -- and even in the raw
  // probe, WITH jump held the whole time, onGround goes false once wedged and never recovers, so
  // the library's own onGround-gated jump trigger can't refire either; this is a lateral
  // corner/edge wedge, not a step she merely needs a boost to clear. Same established mechanic as
  // 1.2.0 (the exact vel.y=0.42 landing-jump impulse, not a teleport -- that shape was tried for
  // the step case and torn out on direct instruction), just gated on the actual wedge signature
  // instead of on jump being held: collided horizontally, both horizontal velocity components
  // near zero, moving toward a goal, for WEDGE_TICK_THRESHOLD consecutive ticks (fast, since this
  // is a sub-second problem, not 1.5.0's multi-second one) so a single incidental corner-bump mid
  // ‑turn doesn't false-trigger. Self-limiting exactly like 1.2.0: the injected impulse makes
  // vel.y positive, so the streak's own velocity check can't be satisfied again until she's
  // wedged afresh.
  // Direct operator instruction, 2026-12-01 ("try both, see if one or both work") -- the other
  // candidate fix for the same sealed-in-rock livelock swim-movements.js's climbLeg() (1.11.0) now
  // also targets directly. This assist's own trigger (collided horizontally, near-zero horizontal
  // velocity, airborne) turns out to fire on essentially EVERY tick of a vertical pillar-up move
  // too, not just a tree-lip wedge -- a 1-wide shaft's walls brush her hitbox on every side by
  // construction, so "collided horizontally" reads true nearly continuously while climbing one,
  // and the vel.y=0.42 hop this fires stomps the precise jump-then-place timing a pillar move
  // needs, so the placed block never lands and the climb can't complete even one step (confirmed
  // live: the "stuck" burst this produced, frozen position, dozens of identical path_update/
  // path_reset cycles). A tree-lip wedge always has at least one open cardinal side to hop into;
  // a pillar shaft has none -- boxed in solid on all 4 cardinal sides at both foot and head height
  // is exactly climbLeg's "stuck IN the shaft" shape, never the lip case this assist was built
  // for, so it now stands aside for it instead of fighting a scaffold move it cannot help.
  function boxedIn(bot) {
    const here = bot.entity?.position?.floored();
    if (!here) return false;
    for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      for (const dy of [0, 1]) {
        const b = bot.blockAt(here.offset(dx, dy, dz));
        if (!b || b.boundingBox !== "block") return false;
      }
    }
    return true;
  }
  // Direct operator instruction, 2026-12-01 ("try both, see if one or both work") -- candidate fix
  // #2 for the same still-open mining-route livelock #1 above targets from the search-budget side.
  // A hop can only ever help a hop-clearable LIP (this assist's original 1.7.0 case) -- it does
  // nothing for a genuine wall she needs to dig through, and live evidence on Babs showed exactly
  // that shape, distinct from the fully-boxed shaft 1.9.0 already stands aside for: wedged, NOT
  // boxed in on all 4 sides (so the hop still fires under the old logic), but pinned against a
  // SINGLE solid wall at both leg and head height with the other 3 cardinal sides open -- a hop
  // can't move her through rock, so it decays straight back to the same wedge every tick, forever.
  // Deliberately gated on candidate #1's own recent-timeout signal (RECENT_TIMEOUT_WINDOW_MS), not
  // "wedged + one wall" alone: that combination also occurs mid-climbLeg (a real move FOUND via a
  // successful search, already executing its own toBreak-list dig per 1.8.0's own open question
  // about that execution) -- digging a wall from here too would race bot.dig() calls against that
  // move's own digging, the identical "stomps precise timing" harm the boxedIn() stand-aside above
  // was built to avoid for the hop. A recent `status=timeout` at this same spot is the positive
  // signal that NO move was found and nothing else is already digging toward a plan -- only then
  // is this the fallback-walk-into-an-undug-wall shape, not a climb in progress. Reuses
  // movements.safeToBreak() -- the exact check the library's own move execution already trusts --
  // so this can never cut through a shelter wall or pen fence it wouldn't otherwise touch, and a
  // digging lock so a slow dig can't be re-triggered mid-swing.
  function singleWallBlocking(bot) {
    const here = bot.entity?.position?.floored();
    if (!here) return null;
    const solidSides = [];
    for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      let bothSolid = true;
      for (const dy of [0, 1]) {
        const b = bot.blockAt(here.offset(dx, dy, dz));
        if (!b || b.boundingBox !== "block") { bothSolid = false; break; }
      }
      if (bothSolid) solidSides.push([dx, dz]);
    }
    return solidSides.length === 1 ? solidSides[0] : null;
  }
  const RECENT_TIMEOUT_WINDOW_MS = 2000;
  let digging = false;
  function digThroughWall(bot, [dx, dz]) {
    if (digging) return;
    const here = bot.entity.position.floored();
    const targets = [here.offset(dx, 0, dz), here.offset(dx, 1, dz)]
      .map((p) => bot.blockAt(p))
      .filter((b) => b && movements.safeToBreak(b));
    if (targets.length < 2) return; // not safe (or not both diggable) -- leave her to the search instead
    digging = true;
    (async () => {
      try {
        for (const block of targets) {
          if (!bot.pathfinder?.isMoving?.()) break;
          await bot.dig(block);
        }
      } catch (err) {
        console.log(`[${USERNAME}] wedge dig-through failed: ${err.message}`);
      } finally {
        digging = false;
      }
    })();
  }
  const WEDGE_TICK_THRESHOLD = 2;
  const WEDGE_VELOCITY_EPSILON = 0.01;
  // 1.11.0 companion signal -- see this file's own header for the live incident (oscillating
  // ~0.017 velocity, just over WEDGE_VELOCITY_EPSILON, that never once read as "wedged" by itself
  // despite 7+ seconds of zero real position change). Anchors to her (x,y,z) the moment she's
  // first collided-horizontally-and-airborne; as long as she stays within WEDGE_POSITION_EPSILON
  // of that anchor, the anchor holds, and once WEDGE_POSITION_WINDOW_MS has passed with it still
  // holding, that's the same "genuinely not moving" signal the velocity check exists to catch,
  // just immune to velocity that never settles near zero. Any real drift past the epsilon resets
  // the anchor to right now, same as genuinely becoming un-wedged. Purely additive: ORed into the
  // same `wedged` flag below, so every existing gate (boxedIn stand-aside, recent-timeout-gated
  // wall dig, the plain hop fallback) applies identically regardless of which signal tripped it.
  const WEDGE_POSITION_WINDOW_MS = 1500;
  const WEDGE_POSITION_EPSILON = 0.05;
  let wedgePositionAnchor = null; // { pos, at }
  let wedgeStreak = 0;
  bot.on("physicsTick", () => {
    if (!bot.pathfinder?.isMoving?.() || bot.entity?.isInWater) { wedgeStreak = 0; wedgePositionAnchor = null; return; }
    const vel = bot.entity?.velocity;
    const velocityWedged = !bot.entity?.onGround && bot.entity?.isCollidedHorizontally && vel &&
      Math.abs(vel.x) < WEDGE_VELOCITY_EPSILON && Math.abs(vel.z) < WEDGE_VELOCITY_EPSILON;

    let positionWedged = false;
    const pos = bot.entity?.position;
    if (!bot.entity?.onGround && bot.entity?.isCollidedHorizontally && pos) {
      const here = new Vec3(pos.x, pos.y, pos.z);
      const now = Date.now();
      if (!wedgePositionAnchor || wedgePositionAnchor.pos.distanceTo(here) >= WEDGE_POSITION_EPSILON) {
        wedgePositionAnchor = { pos: here, at: now }; // first sample, or real drift -- restart the clock
      } else {
        positionWedged = now - wedgePositionAnchor.at >= WEDGE_POSITION_WINDOW_MS;
      }
    } else {
      wedgePositionAnchor = null;
    }

    const wedged = velocityWedged || positionWedged;
    if (!wedged) { wedgeStreak = 0; return; }
    wedgeStreak++;
    if (wedgeStreak < WEDGE_TICK_THRESHOLD) return;
    wedgeStreak = 0;
    if (boxedIn(bot)) return; // dig-blocked shaft, not a hop-clearable lip -- see comment above
    if (Date.now() - lastTimeoutAt < RECENT_TIMEOUT_WINDOW_MS) {
      const wall = singleWallBlocking(bot);
      if (wall) { digThroughWall(bot, wall); return; }
    }
    bot.entity.velocity.y = 0.42;
  });
  // Direct report, 2026-11-27 ("they're still standing there seemingly stuck"), a long-standing
  // issue per this file's own liquidCost/entityCost history above, only root-caused live now:
  // live DEBUG_PHYSICS data (MC_DEBUG_PHYSICS=true, index.js) showed a swimming bot holding
  // forward+jump correctly every tick (vertical swim progress genuinely works), but mineflayer-
  // pathfinder's own monitorMovement never engages sprint while in water -- its sprint gate
  // (canStraightLine/canSprintJump) is a walking-path heuristic that never checks water at all.
  // Vanilla's own non-sprint swim speed is slow enough that a genuinely-progressing horizontal
  // swim can still trip the library's fixed 3500ms stuck timeout long before she's actually
  // stuck, repeating the same failed leg forever. Forcing sprint while swimming toward a goal is
  // the same vanilla mechanic a real player already has (sprint-swimming), not a new capability
  // -- just one this library's own sprint heuristic never considered. Registered after
  // mineflayer-pathfinder's own physicsTick listener (setupPathfinding runs once pathfinder is
  // already injected), so this always has the last word for the next tick's simulation.
  bot.on("physicsTick", () => {
    if (bot.entity?.isInWater && bot.pathfinder?.isMoving?.()) bot.setControlState("sprint", true);
  });

  // Generic stuck-loop breaker (1.5.0) -- see this file's own header for the live incident. The
  // dig_error burst-detector above only ever watches reason === "dig_error"; this is the same
  // shape for plain "stuck", which had no equivalent. Each "stuck" reset already represents the
  // library's own fixed ~3500ms no-progress timeout firing once, so unlike dig_error (which can
  // refire many times per second) a handful of consecutive occurrences is already a strong signal
  // -- no time window needed, just a run length.
  // Direct request, 2026-12-01, found investigating the sealed-in-rock live-test timeout: the
  // same "stuck" reason covers at least two different physical shapes (a horizontal wedge the
  // 1.7.0 assist above targets, and whatever else leaves no onGround/no net motion), and without
  // the physics state at the moment it fires there was no way to tell which one a given run hit
  // from the log alone -- same evidence-based reasoning as the dig_error diagnostic above.
  bot.on("path_reset", (reason) => {
    if (reason !== "stuck") return;
    const e = bot.entity;
    if (!e) return;
    console.log(`[${USERNAME}] stuck: onGround=${e.onGround} collidedHoriz=${e.isCollidedHorizontally} ` +
                `vel=(${e.velocity.x.toFixed(3)},${e.velocity.y.toFixed(3)},${e.velocity.z.toFixed(3)}) ` +
                `isInWater=${e.isInWater} yaw=${e.yaw.toFixed(2)}`);
    const here = e.position.floored();
    const ring = [[1,0],[-1,0],[0,1],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]];
    for (const [dx, dz] of ring) {
      for (const dy of [0, 1]) {
        const b = bot.blockAt(here.offset(dx, dy, dz));
        if (b && b.boundingBox === "block") {
          console.log(`[${USERNAME}] stuck: solid at (${dx>=0?"+":""}${dx},${dy>=0?"+":""}${dy},${dz>=0?"+":""}${dz}) = ${b.name}`);
        }
      }
    }
  });
  const STUCK_BURST_THRESHOLD = 3;
  const STUCK_PROGRESS_EPSILON = 1.0;
  let stuckPositions = [];
  // 1.11.0 candidate #2 -- see this file's own header for the live incident (a perfectly fine
  // command's goal killed by this detector, then the SAME command succeeding unaided 34s later).
  // One try at the SAME hop/wall-dig recovery the physicsTick wedge assist above owns, per burst,
  // before paying the cost of setGoal(null) -- not a loop, not a skip of the 1.5.0 guarantee this
  // detector exists to provide: if the recovery was already tried this burst, or there's nothing it
  // can do (boxed in, no single wall, not even collided horizontally -- a "stuck" reset can fire for
  // reasons that assist was never built for), it falls straight through to the real abandon below.
  // Bounded to at most one extra ~3.5s stuck-timeout cycle of grace, never unbounded.
  let stuckRecoveryTried = false;
  bot.on("path_reset", (reason) => {
    if (reason !== "stuck") {
      stuckPositions = []; // something else changed -- give the new state a fresh chance
      stuckRecoveryTried = false;
      return;
    }
    const pos = bot.entity?.position;
    if (!pos) return;
    stuckPositions.push(new Vec3(pos.x, pos.y, pos.z)); // same copy-out pattern as dig_error's own lastPathToBreak use above
    if (stuckPositions.length > STUCK_BURST_THRESHOLD) stuckPositions.shift();
    if (stuckPositions.length < STUCK_BURST_THRESHOLD) return;
    const moved = stuckPositions[0].distanceTo(stuckPositions[stuckPositions.length - 1]);
    if (moved >= STUCK_PROGRESS_EPSILON) { stuckRecoveryTried = false; return; } // genuinely inching forward, not deadlocked
    if (!stuckRecoveryTried) {
      stuckRecoveryTried = true;
      const e = bot.entity;
      if (e && !e.onGround && e.isCollidedHorizontally && !boxedIn(bot)) {
        const wall = singleWallBlocking(bot);
        stuckPositions = [];
        if (wall) {
          console.log(`[${USERNAME}] stuck burst -- giving the wall-dig recovery one try before abandoning`);
          digThroughWall(bot, wall);
        } else {
          console.log(`[${USERNAME}] stuck burst -- giving the hop recovery one try before abandoning`);
          e.velocity.y = 0.42;
        }
        return;
      }
    }
    console.log(`[${USERNAME}] stuck burst -- ${STUCK_BURST_THRESHOLD} consecutive "stuck" ` +
      `resets with only ${moved.toFixed(2)} blocks of real progress, abandoning goal`);
    stuckPositions = [];
    stuckRecoveryTried = false;
    bot.pathfinder.setGoal(null);
  });

  return movements;
}
