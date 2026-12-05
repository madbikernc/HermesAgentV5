// Version: 1.12.4
//
// 1.12.4 (2026-12-04, fleet health check): craftRecipe/smeltItem/viewChest each discarded the
// result of their own pre-interact navigation call (goToNearestBlock/goToPosition) and fell
// through to bot.craft()/bot.openFurnace()/bot.openContainer() regardless -- confirmed live, 31
// "Event windowOpen did not fire within timeout of 20000ms" failures in 4.5h on the freshly
// reinitialized world's harder, unexplored terrain (25 craftRecipe, 2 smeltItem, 2 upgradeToIron
// (downstream of smeltItem), 1 viewChest), each one a 20s mineflayer library timeout instead of
// goToPosition's own fast, clear "Unable to reach X" failure. goToNearestBlock itself had the
// same bug one layer down -- always `return true` regardless of its own goToPosition call's real
// result, so even a caller that DID check it would never have seen the failure. All four now
// check and bail with a clear log on a failed approach, before ever attempting the interact
// (smeltItem bails before bot.modes.pause("unstuck") specifically, so a failed approach never
// leaves that mode paused with nothing left to resume it).
//
// 1.12.3 (2026-12-02, fleet health check): placeBed's own "nearest free space happens to be
// right where she's standing, so step 3 blocks away and retry once" workaround only fixed a
// CRAMPED room -- in open ground (the live-test arena once reset to bare air, or honestly most
// outdoor terrain), the nearest free cell to wherever she's currently standing is always within
// a block or two of her by definition, so stepping away just relocates the exact same problem
// and every one of the four distance attempts failed, even in a wide-open room
// (minecraft-bots-tests-live.service: "Could not find a clear, open spot to place a bed", live-
// confirmed via a debug trace showing getNearestFreeSpace() correctly finding an open 2x2 cell
// every single time -- just always the ONE right next to her). Root-caused to
// getNearestFreeSpace() itself always returning the literal nearest match with no way to ask for
// one far enough away to place into -- fixed there instead (world.js 1.3.0's new minDistance
// parameter), so this now just asks for a spot at least 2 blocks off and uses whatever comes
// back, no stepping-away dance needed in either an open or a cramped room.
//
// 1.12.2 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 50, direct operator question "why are
// they not fleeing or fighting?"): root-caused and fixed a real bug -- self_defense and cowardice
// (modes.js's own fight/flee reflexes) were permanently disabled fleet-wide, confirmed live from
// 48+ hours of journal history with zero "Fighting X!"/"Aaa! A X!" trigger lines on either bot
// despite hostile mobs standing 0.5-1.8 blocks away repeatedly, including within 30 seconds of a
// fresh process restart. bot.modes.pause(name) saves the mode's on/off state once (guarded by
// `_savedOn === undefined`) and only bot.modes.unpause(name) restores it -- but attackNearest()
// (cowardice), defendSelf() (self_defense + cowardice), and goToPlayer() (self_defense +
// cowardice) each paused and never unpaused, so the FIRST call to any of these three functions in
// a bot's process lifetime turned both reflexes off for good. followPlayer(), a few dozen lines
// below goToPlayer() in this same file, already shows the correct symmetric pattern (pause when
// far, unpause when near) for a different set of modes -- proof this was an oversight, not a
// design choice. Fixed by wrapping each function's body in try/finally and unpausing in the
// finally, so an exception, an interrupt, or an early return can't leave the reflexes stuck off
// either (unpause() on a mode that was never paused is a documented no-op, so calling it
// unconditionally in attackNearest()'s finally for self_preservation, which it only conditionally
// pauses, is safe).
//
// 1.12.1 (2026-12-01, MINECRAFT_BOTS_RESTART_PLAN.md Phase 48, direct operator instruction "open
// investigation"): root-caused the live "Ranching: builds a pen..." failure the Phase 42 note had
// flagged as a "pre-existing pathfinder-performance condition," confirmed live it was not a
// performance issue at all. placeBlock()'s "back away before placing" GoalInvert maneuver (and
// three other direct-GoalInvert retreat/back-away maneuvers found to share the identical shape:
// defendSelf()'s melee retreat, moveAwayFromEntity(), avoidEnemies()) built a bare `new
// Movements(bot)` and handed it straight to bot.pathfinder.goto()/setGoal(), bypassing
// goToGoal()'s own non-destructive-preferred/destructive-fallback logic entirely. tuneMovements()
// never touches `canDig`, so it stayed at the mineflayer-pathfinder library's own implicit `true`
// default. While buildPen() closes a 5x5 fence ring, backing 2 blocks away from a freshly-placed
// fence post became expensive enough (observed live: partial-path cost 47.8-189.0, pruned by
// astar.js's own searchRadius ceiling) that digging straight down through the test arena's thin
// floor -- which satisfies "2 blocks from the target" just as validly as a sideways detour --
// scored cheaper. Live-reproduced a ~147-block fall through the floor to real unmodified terrain,
// followed by swim-movements.js's own legitimate climb-back-up fallback exhausting the search
// budget on repeated attempts until the raw library's own `"Took to long to decide path to
// goal!"` Timeout surfaced. Fixed by setting `canDig = false` explicitly on each of these four
// throwaway Movements instances -- a retreat/back-away maneuver should never be satisfied by
// digging a hole under the bot's own feet. Live-verified against the real bot-sandbox server from
// a disposable copy: pre-fix, two independent Ranching runs reproduced the same fall/timeout
// (partial-path cost 96.7 and 189.0); post-fix, a third run completed pen-build/herd/breed cleanly
// (status=success throughout, cost <= 6.8, no fall). defendSelf()'s own chase maneuver (a few
// lines above its retreat) is legitimate real-travel digging (chasing an enemy), not this bug's
// shape, left alone. Writing the regression test for this surfaced a second, related gap:
// goToGoal()'s own "non-destructive" path (moveAway(), placeBlock()'s approach-nav,
// tillAndSow(), and activateNearestBlock() all route through it) was never actually canDig:false
// either -- it only set digCost=10, a *lower* cost than the tuned default of 15, which if
// anything made digging more attractive, not less. Closed the same way: nonDestructiveMovements
// now sets canDig=false (the now-redundant digCost=10 line removed), with destructiveMovements
// as the real fallback when a genuinely non-destructive path doesn't exist -- same two-tier
// structure as before, just with "non-destructive" actually meaning it.
//
// 1.12.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 46, direct operator instruction "Start
// on all"): craftRecipe() closes a real, long-flagged regression versus the old, archived
// architecture -- no sub-ingredient auto-chaining. Confirmed by reading the function: when
// `bot.recipesFor()` (which only ever returns recipes the bot can CURRENTLY afford) comes back
// empty, craftRecipe() just reported "you do not have the resources" and gave up, even when a
// missing ingredient was itself trivially craftable from what the bot already held (e.g. asking
// for a stick with logs but no planks on hand). Fixed: on that empty-recipes path (after the
// existing table-placement logic has already ruled out "needs a table" as the cause), reads the
// unaffordable recipe's own ingredient list, and for each ingredient that's short AND itself has
// a crafting recipe (a raw/mined material never qualifies), recursively craft it one run at a
// time -- rechecking real inventory after each run rather than precomputing an exact run count
// from a sub-recipe's own output-per-run, which this file doesn't assume the shape of -- then
// retries the original recipe fetch. Bounded two ways: CRAFT_CHAIN_MAX_DEPTH=3 (how many
// ingredient levels deep the chain can go) and CRAFT_CHAIN_MAX_ATTEMPTS=8 (how many runs of one
// sub-ingredient it will try before giving up on it), plus an explicit identity guard so a
// recipe can never chain into itself. Lives inside craftRecipe() itself, not a separate wrapping
// function -- every existing caller (progression-skills.js's bootstrapTools()/upgradeToIron(),
// shelter-skills.js, commands.js's own !craftRecipe) already calls craftRecipe() expecting it to
// "just work," and this project's own history (Phases 29-33's atomic-vs-orchestrator judgment
// calls) only splits into a separate orchestrator when the added behavior is itself a distinct,
// nameable action -- auto-chaining missing materials is squarely part of what "craft this" means.
// Live-testing (crafting a stick from a log alone, no planks on hand) found a real, intermittent
// race: a chain-crafted ingredient's own bot.craft() can still be settling server-side the instant
// it resolves, so recipesFor()/craft() for the ORIGINAL item, run immediately after, missed the
// just-crafted ingredient roughly half the time across repeated live runs despite
// world.getInventoryCounts() already reporting it correctly. Fixed with a short settle delay
// (300ms), paid only when a chain actually happened -- same shape as this project's other
// settle-delay fixes (e.g. buildShelter's door-facing wait).
//
// 1.11.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 44): root-caused the "Mining: exposed
// stone is mined before nearer buried stone" live-test failure that Phase 43's fail-fast fix
// surfaced instead of masking with an infinite hang. Reproduced live with a raw probe bot
// (aroundprobe.mjs): the "buried" stone sits dead-center in a solid 3x3x3 dirt cube with zero
// exposed faces, while the "open" stone has clear air on every side. collectBlock() fetched only
// the single nearest-by-raw-distance candidate (`getNearestBlocksWhere(..., 64, 1)`) with no
// fallback -- the buried stone is physically nearer, so it was always candidate #1, and reaching
// it needs the search to tunnel in within pathfinder's own thinkTimeout budget, which it couldn't
// do, so the whole call failed outright instead of ever trying the farther, trivially-reachable
// open stone. Fixed: fetches a small pool of candidates (MINING_CANDIDATE_POOL=6), tries exposed
// ones (new isBlockBuried() check) before fully-buried ones regardless of raw distance, and falls
// back to the next candidate -- tracked via a per-call failedPositions list, so a known-bad
// position is never retried within the same collectBlock() call -- if one throws. The
// failedPositions check itself introduced a second, independent live bug (caught by a stack
// trace, not guessed): mineflayer's own bot.findBlocks() calls this file's matching predicate
// with a provisional block during its internal section scan, before a position is attached to
// it -- true for ordinary candidates too, just never exercised before, since the only prior
// position read here (the old `exclude` check) sat behind `if (exclude)`, which almost every
// real caller leaves null. matchesPosition() now guards against a missing position instead of
// throwing (see its own comment, right below).
//
// 1.10.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 43, found while investigating a
// live-test pathfinder-timeout report): collectBlock()'s own tuned `movements` (tuneMovements(),
// right below) was only ever used locally to filter candidate blocks via safeToBreak -- it was
// never actually handed to the bot. mineflayer-collectblock's own `collect()` builds its own
// untuned `new Movements(bot)` at plugin-construction time and unconditionally calls
// `bot.pathfinder.setMovements()` with THAT on every single call (confirmed directly in
// node_modules/mineflayer-collectblock/lib/CollectBlock.js), which would otherwise discard every
// real tuning (digCost, liquidCost, entityCost, blocksCantBreak) this file and pathfinding.js
// have built up. **Correction, same investigation:** pathfinding.js's own setupPathfinding()
// already closed this exact gap for every real bot back on 2026-09-13 (`bot.collectBlock.movements
// = movements`, its own comment confirms) -- production was never actually exposed to this, only
// tests/live.test.mjs was, since that harness never called setupPathfinding() at all (now fixed
// separately, see that file's own 2.0.1 header). Kept here anyway as real defense-in-depth, so
// this function doesn't depend on that prior setup step having already run: assigns our own
// already-tuned instance onto `bot.collectBlock.movements` before calling `.collect()`, since the
// plugin re-reads that property each call rather than trusting whatever is already active on
// bot.pathfinder.
//
// 1.9.3 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 38, found by actually RUNNING the live
// shelter-build scenario): 1.9.2's own step-away fix repeated on every one of the 4 distance
// attempts, with nothing to bound it -- inside buildShelter's own small interior, this marched
// the bot through the door and 10+ blocks away over successive iterations, landing the bed
// nowhere near the room. Bounded to one relocation for the whole function call.
//
// 1.9.2 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 37, found by actually RUNNING the live
// bed-placement scenario): getNearestFreeSpace() always returns the single nearest match
// regardless of maxDistance, so placeBed()'s own widening-distance retry loop never actually
// changed candidates -- and the nearest "free" cell is very often right where the bot is already
// standing, which fights her own hitbox when placing. Now steps a few blocks clear and searches
// again before accepting a candidate that close.
//
// 1.9.1 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 35, found by actually RUNNING the fixed
// live-test scenario, not just reading the code): 1.7.1's own fix checked bot.entities[entity.id]
// to tell a kill from a flee, reasoning it holds anything mineflayer tracks regardless of
// distance -- wrong, confirmed live: mineflayer drops an entity from bot.entities once the SERVER
// stops sending updates for it being out of tracking range, not only on death, so the live test's
// own tanky husk teleported 600 blocks away still read as a false kill. Switched to mineflayer's
// own "entityDead" event, fired specifically on a confirmed death, never on merely leaving range --
// the real, unambiguous signal, and the same mechanism the old architecture's own attack action
// used (understood correctly only now, via this live run, not copied from it directly).
//
// 1.9.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 40): new harvestRipeCrops()/
// startFarmPlot() -- tillAndSow() already existed but no command or reflex ever reached it, and
// ripe-only harvesting/replanting from drops had no equivalent at all. harvestRipeCrops() picks
// up a broken crop's drops BEFORE trying to replant (not after), so a crop she didn't plant
// herself still has a seed available by the time replanting is attempted, without needing two
// separate passes. Per-species ripe age is a real, hand-checked fact (beetroot's own 0-3 range,
// not wheat/carrots/potatoes' 0-7) -- not assumed uniform. startFarmPlot() tries the bot's current
// footprint first, falling back to a water-adjacent spot if nothing there was plantable.
//
// 1.8.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 37): new placeBed() -- goToBed() only
// ever walked to and slept in an EXISTING bed; nothing placed one. Beds are colour-qualified items
// (Phase 19's real "Invalid item type: bed" gotcha, index.js's own 4.15.0 header), so this looks
// for whatever *_bed item is actually held rather than a literal name. Site search reuses
// world.getNearestFreeSpace() (no new site-finder invented) across widening distances, re-checking
// for an occupying entity fresh on every attempt (the server refuses a bed whose cell something is
// standing in), and verifies success by finding whichever real cardinal neighbour became a bed
// after placing -- the second half lands wherever the bot was actually facing, not a fixed offset.
//
// 1.7.2 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 36, found porting tests/live.test.mjs's
// "won't set a furnace on a chest lid" scenario): placeBlock()'s real (non-cheat) placement path
// never consulted shelter.js's own wouldBlockAccess() -- the fixture-access rule swim-movements.js
// already enforces for incidental digging had no equivalent on the placement side, so a solid
// block could land on a chest's lid, a bed's last approach cell, or a shelter's only doorway as
// freely as anywhere else. Now checked and refused, with a real reason, before placing.
//
// 1.7.1 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 35, found porting tests/live.test.mjs's
// own "lost track" scenario): attackEntity()'s kill loop exited once the target left the 24-block
// radius, which is also true for a target that just fled rather than died -- "Successfully killed"
// was logged either way. Now exits on the same radius check but then checks bot.entities[entity.id]
// (unaffected by distance, only cleared on real removal) to tell the two apart, logging "Lost track
// of X" and returning false for a fled target instead of a false kill.
//
// 1.7.0 (2026-11-29, MINECRAFT_BOTS_RESTART_PLAN.md Phase 31): smeltItem() had two real, live bugs
// found while researching the iron-pickaxe curriculum stage, both the same anti-pattern this file
// already fixed once for crafting tables (1.5.0 below) and once for furnace fuel specifically:
// (1) putFuel() had no error handling -- a fuel slot that's already capped (or a put_fuel amount
// over one stack for a low-efficiency fuel) throws, aborting the whole smelt even with enough
// fuel already present; now wrapped in try/catch, falling through instead of aborting. (2) every
// exit path collected a furnace this call had just placed, the same "immediately picks the
// utility block back up" bug 1.5.0 fixed for crafting tables, left unfixed here -- now checks
// world-memory for a known furnace before placing a new one, and no longer collects one it
// placed, so a smelted furnace stays a shared, reusable resource like a crafting table does.
//
// 1.6.0 (2026-11-29, direct instruction: "look in the archive for the chest use/re-use/
// consolidation fixes. examine them and bring them forward"): putInChest/takeFromChest used to
// target the single nearest chest with zero awareness of what was already inside it --
// ported the archived fleet's content-aware chest selection (action-chests.js's
// rankStoreChests()/itemFamily(), now world-memory.js 2.2.0) so storing an item walks past a
// nearer empty chest to a farther one already holding that item or its family, and taking an
// item prefers a chest actually known to have it. New consolidateChests() ports the archived
// consolidate_chests action: finds one item family split across two known chests and moves the
// smaller pile into the larger, in whole stacks, leaving neither bot's own held items with it.
// Every real chest interaction now also calls world-memory's recordChestSnapshot() so the
// content memory stays live. Not ported, flagged rather than silently dropped (see
// tests/legacy-baseline/chests.test.mjs's own remaining test.todo entries): the archive's
// deterministic "inventory full -> place a new chest" behavior and its fleet-wide chest_built
// broadcast, since no automatic-skill-trigger mechanism exists in this architecture to hang
// either on -- placing a new chest, like placing anything else, is left to the model's own
// !placeHere/!craftRecipe choice.
//
// 1.5.0 (2026-11-29, direct instruction: "fix it. they should use existing tables within a
// reasonable range rather than place a new one or waste resources creating one"): craftRecipe()
// already checked for a crafting table within 16 blocks before placing a new one, but that check
// is local only -- bot.findBlocks() sees only this bot's own currently-loaded chunks, blind to a
// table another bot (or this same bot, earlier) placed just out of range or in a chunk that
// hasn't rendered for it right now. It now also asks world-memory (shared across both bots and
// hosts) for a known table within craftingTableSearchRange before giving up and placing one.
// Worse, when it DID place one out of necessity, it picked that exact table back up the moment
// crafting finished -- confirmed live, 6 scattered crafting_table world-memory sightings despite
// that, because every single craft needing a table paid to place-then-pick-up a disposable one
// instead of ever leaving a real, reusable table behind. It no longer collects a table it placed;
// it's left standing as a shared resource the next craft (by any bot) can walk to instead of
// making its own. The ghost-sighting half of that live evidence is world-memory.js 2.1.0's own
// fix -- collectBlock()/breakBlockAt() below now call its new forgetSighting() whenever a notable
// block is actually destroyed, so a block that's gone stops being reported as known.
//
// 1.4.0 (2026-11-29, direct instruction following "evaluate their actions for useful progress" --
// a fresh live journal pull showed both bots frozen in place for 150-245 decision ticks straight):
// goToSurface() reported success and logged "You have reached..."/"Going to the surface at y=Y"
// every single time it ran, even when the bot was already standing on the topmost block of its
// own column and never moved an inch -- the decision-stall NOTICE (4.10.0) kept firing and kept
// being ignored because, from the model's side, the command never actually failed. goToSurface()
// now detects the already-there case up front and reports it as a distinct, non-success outcome
// instead of calling goToPosition at all. See skills.js's own goToSurface() for the full comment.
//
// 1.3.0 (2026-11-28, direct report -- "look deeper. the bots are NOT moving, even when they say
// they are"): adaptation 1 below ("SwimMovements... carries the water-handling/dig-cost/climb-
// assist fixes") was only half true -- the SwimMovements CLASS (water depth-changing,
// MAX_DIG_LABOR_COST) does carry over on every `new Movements(bot)` here, but the runtime TUNING
// pathfinding.js's setupPathfinding() applies to its own instance (canOpenDoors, liquidCost=20,
// entityCost=8, digCost=15, blocksCantBreak exclusions) is a property mutation on one specific
// object, not a class default, and every one of this file's own ~18 fresh `new Movements(bot)`
// calls got none of it -- left at the library's own digCost=1, which (confirmed live on
// dgx-spark) explodes the pathfinder's search space against any non-trivial destination into
// 1000-2400+ visited nodes per search, timing out without ever finding a route. Every call site
// now wraps its own `new Movements(bot)` in pathfinding.js's new exported `tuneMovements(bot, ...)`
// before applying its own narrower overrides on top (unchanged) -- see pathfinding.js 1.5.0's own
// header for the full live evidence.
//
// 1.2.0 (2026-11-28): direct request ("have prometheus record... mobs killed/blocks placed/
// blocks destroyed/items created... by bot") -- three one-line additions at each function's own
// existing success point, metrics.js's new recordMobKilled/recordBlockPlaced/recordItemsCrafted.
// Blocks mined are NOT instrumented here: every dig path in this file (collectBlock, breakBlockAt,
// digDown, ...) already funnels through bot.dig(), and mineflayer's own diggingCompleted event
// fires once per completed dig regardless of call site -- index.js hooks that single event
// instead, so no skills.js dig path needed touching. craftRecipe records the real inventory delta
// (recipe yield varies, and a short-on-resources craft produces fewer than requested), not the
// craft-operation count.
//
// 1.1.0 (2026-11-27): direct request, following the legacy-baseline test suite's two confirmed
// chest regressions -- chest lookups widened from mineflayer-pathfinder's 32-block default to the
// archived fleet's own tuned CHEST_SEARCH_RADIUS (128), plus a short-lived in-process miss cache
// (findNearestChest()) so an immediate retry from the same spot doesn't re-scan for nothing.
// goToBed()'s own direct bot.findBlocks() call now goes through world.getNearestBlocksWhere()
// instead, closing the one gap in that module's shared discovery-recording chokepoint (see
// world-memory.js) -- a found bed is now recorded there too, same as chests/furnaces/ore.
//
// Bot action library, ported from Mindcraft's src/agent/library/skills.js
// (https://github.com/kolbytn/mindcraft) -- every exported function kept at its original name and
// `async function name(bot, ...args)` signature, returning the same truthy/falsy success value, so
// a command layer written against Mindcraft's own convention still works against this.
//
// Four adaptations from the original, everywhere they apply:
// 1. `new pf.Movements(bot)` -> `new Movements(bot)`, this project's own SwimMovements subclass
//    (swim-movements.js) -- carries the water-depth-changing fix and MAX_DIG_LABOR_COST cap.
//    Mindcraft's originals always just install whatever Movements is passed to
//    bot.pathfinder.setMovements(); swapping the class is that half of the change.
// 1a. Every `new Movements(bot)` is then wrapped in pathfinding.js's `tuneMovements(bot, ...)`
//    before any of this file's own narrower overrides -- the CLASS swap above carries water/dig-
//    cap behavior, but the RUNTIME property tuning (canOpenDoors, liquidCost, entityCost, digCost,
//    blocksCantBreak) lives on one specific instance in pathfinding.js's setupPathfinding(), not
//    the class, and a fresh instance here got none of it until skills.js 1.3.0 (confirmed live,
//    2026-11-28: untuned digCost=1 explodes the pathfinder's search space against any non-trivial
//    destination -- see pathfinding.js 1.5.0's own header).
// 2. `mc.foo(x)` -> `mc.foo(bot, x)` -- this project's mcdata.js shim takes `bot` explicitly rather
//    than relying on a module-level global set by Mindcraft's own initBot() (not ported here).
// 3. craftRecipe's post-craft `bot.armorManager.equipAll()` -> `equipBestArmor(bot)` from this
//    project's own equipment.js -- mineflayer-armor-manager isn't an installed dependency here,
//    and equipment.js's own armor selection is more deliberate than Mindcraft's "equip everything".
//
// Everything else -- including every call into `bot.modes.pause/unpause/isOn`, `bot.interrupt_code`,
// and `bot.output` -- is kept verbatim. Those are Mindcraft's own execution-context contract: a
// ported modes.js must set `bot.modes`, and whatever drives the decision loop (index.js) must set
// `bot.interrupt_code` on interruption and read `bot.output` after a command runs. Neither skill
// function here does its own arbiter.js control-management -- confirmed while porting, none of the
// originals touch arbiter/requestControl/holdsControl at all; that's modes.js/commands.js's job.

import * as mc from "./mcdata.js";
import * as world from "./world.js";
import * as worldMemory from "./world-memory.js";
import pf from "mineflayer-pathfinder";
import Vec3 from "vec3";
import { SwimMovements as Movements } from "./swim-movements.js";
import { tuneMovements } from "./pathfinding.js";
import { equipBestArmor } from "./equipment.js";
import { wouldBlockAccess } from "./shelter.js";
import { recordMobKilled, recordBlockPlaced, recordItemsCrafted } from "./metrics.js";

export function log(bot, message) {
  bot.output += message + "\n";
}

async function autoLight(bot) {
  if (world.shouldPlaceTorch(bot)) {
    try {
      const pos = world.getPosition(bot);
      return await placeBlock(bot, "torch", pos.x, pos.y, pos.z, "bottom", true);
    } catch (err) {
      return false;
    }
  }
  return false;
}

async function equipHighestAttack(bot) {
  let weapons = bot.inventory.items().filter((item) => item.name.includes("sword") || (item.name.includes("axe") && !item.name.includes("pickaxe")));
  if (weapons.length === 0) weapons = bot.inventory.items().filter((item) => item.name.includes("pickaxe") || item.name.includes("shovel"));
  if (weapons.length === 0) return;
  weapons.sort((a, b) => b.attackDamage - a.attackDamage);
  const weapon = weapons[0];
  if (weapon) await bot.equip(weapon, "hand");
}

const CRAFT_CHAIN_MAX_DEPTH = 3;
const CRAFT_CHAIN_MAX_ATTEMPTS = 8;

export async function craftRecipe(bot, itemName, num = 1, _chainDepth = 0) {
  /** Attempt to craft the given item name from a recipe. May craft many items. */
  if (mc.getItemCraftingRecipes(bot, itemName) == null) {
    log(bot, `${itemName} is either not an item, or it does not have a crafting recipe!`);
    return false;
  }

  let recipes = bot.recipesFor(mc.getItemId(bot, itemName), null, 1, null);
  let craftingTable = null;
  const craftingTableRange = 16;
  // 1.5.0: wider than craftingTableRange on purpose -- this asks world-memory (shared across
  // both bots and hosts, not just this bot's own loaded chunks), so it's worth walking a little
  // further to an already-known table before paying to make a new one.
  const craftingTableSearchRange = 48;
  placeTable: if (!recipes || recipes.length === 0) {
    recipes = bot.recipesFor(mc.getItemId(bot, itemName), null, 1, true);
    if (!recipes || recipes.length === 0) break placeTable;

    craftingTable = world.getNearestBlock(bot, "crafting_table", craftingTableRange);
    if (craftingTable === null) {
      const known = await worldMemory.findNearby("crafting_table", bot.entity.position, craftingTableSearchRange);
      if (known) {
        await goToPosition(bot, known.x, known.y, known.z, 4);
        craftingTable = world.getNearestBlock(bot, "crafting_table", craftingTableRange);
      }
    }
    if (craftingTable === null) {
      const hasTable = world.getInventoryCounts(bot)["crafting_table"] > 0;
      if (hasTable) {
        const pos = world.getNearestFreeSpace(bot, 1, 6);
        await placeBlock(bot, "crafting_table", pos.x, pos.y, pos.z);
        craftingTable = world.getNearestBlock(bot, "crafting_table", craftingTableRange);
      } else {
        log(bot, `Crafting ${itemName} requires a crafting table.`);
        return false;
      }
    }
    if (craftingTable) recipes = bot.recipesFor(mc.getItemId(bot, itemName), null, 1, craftingTable);
  }
  if ((!recipes || recipes.length === 0) && _chainDepth < CRAFT_CHAIN_MAX_DEPTH) {
    // Not a missing-table problem (ruled out above) -- missing ingredients. Chain-craft whichever
    // of THIS recipe's own ingredients are themselves short and themselves craftable, then retry.
    // One run at a time, rechecked against real inventory after each: a sub-recipe's own output
    // count per run isn't something this file assumes the shape of, so this is self-correcting
    // regardless, rather than trying to precompute an exact run count from recipe metadata.
    const recipeInfo = mc.getItemCraftingRecipes(bot, itemName)[0][0];
    let chained = false;
    for (const [ingredientName, perCraft] of Object.entries(recipeInfo)) {
      if (ingredientName === itemName) continue; // never chain into the item currently being chased
      const needed = perCraft * num;
      if ((world.getInventoryCounts(bot)[ingredientName] ?? 0) >= needed) continue;
      if (mc.getItemCraftingRecipes(bot, ingredientName) == null) continue; // raw material -- mined, not crafted
      for (let attempt = 0; attempt < CRAFT_CHAIN_MAX_ATTEMPTS &&
           (world.getInventoryCounts(bot)[ingredientName] ?? 0) < needed; attempt++) {
        chained = true;
        if (!(await craftRecipe(bot, ingredientName, 1, _chainDepth + 1))) break;
      }
    }
    // A chain-crafted ingredient's own bot.craft() can still be settling server-side (window/
    // inventory sync) the instant it resolves -- found live, Phase 46: recipesFor()/craft() for
    // THIS item, run immediately after, intermittently missed the just-crafted ingredient despite
    // world.getInventoryCounts() already reporting it, failing or hanging about half the time
    // across repeated live runs. Same shape as this project's other settle-delay fixes elsewhere
    // (e.g. buildShelter's door-facing wait) -- only paid when a chain actually happened.
    if (chained) await new Promise((resolve) => setTimeout(resolve, 300));
    recipes = craftingTable
      ? bot.recipesFor(mc.getItemId(bot, itemName), null, 1, craftingTable)
      : bot.recipesFor(mc.getItemId(bot, itemName), null, 1, null);
  }
  if (!recipes || recipes.length === 0) {
    const recipeInfo = mc.getItemCraftingRecipes(bot, itemName)[0][0];
    log(bot, `You do not have the resources to craft a ${itemName}. It requires: ${Object.entries(recipeInfo).map(([k, v]) => `${k}: ${v}`).join(", ")}.`);
    return false;
  }

  if (craftingTable && bot.entity.position.distanceTo(craftingTable.position) > 4) {
    // Direct finding, 2026-12-04: this call's result was discarded -- a failed approach (common
    // on the freshly reinitialized world's unexplored terrain) fell straight through to bot.craft(),
    // which hangs the full 20s mineflayer windowOpen timeout instead of failing fast.
    if (!(await goToNearestBlock(bot, "crafting_table", 4, craftingTableRange))) {
      log(bot, `Could not reach the crafting table.`);
      return false;
    }
  }

  const recipe = recipes[0];
  const inventory = world.getInventoryCounts(bot);
  const requiredIngredients = mc.ingredientsFromPrismarineRecipe(bot, recipe);
  const craftLimit = mc.calculateLimitingResource(inventory, requiredIngredients);

  const beforeCount = world.getInventoryCounts(bot)[itemName] ?? 0;
  await bot.craft(recipe, Math.min(craftLimit.num, num), craftingTable);
  const afterCount = world.getInventoryCounts(bot)[itemName] ?? 0;
  recordItemsCrafted(itemName, afterCount - beforeCount);
  if (craftLimit.num < num) log(bot, `Not enough ${craftLimit.limitingResource} to craft ${num}, crafted ${craftLimit.num}. You now have ${world.getInventoryCounts(bot)[itemName]} ${itemName}.`);
  else log(bot, `Successfully crafted ${itemName}, you now have ${world.getInventoryCounts(bot)[itemName]} ${itemName}.`);

  await equipBestArmor(bot);

  return true;
}

export async function wait(bot, milliseconds) {
  /** Waits for the given number of milliseconds, interruptible. */
  let timeLeft = milliseconds;
  const startTime = Date.now();
  while (timeLeft > 0) {
    if (bot.interrupt_code) return false;
    const waitTime = Math.min(2000, timeLeft);
    await new Promise((resolve) => setTimeout(resolve, waitTime));
    timeLeft = milliseconds - (Date.now() - startTime);
  }
  return true;
}

export async function smeltItem(bot, itemName, num = 1) {
  /** Puts 1 fuel in furnace and smelts the given item name until the furnace runs out of fuel or input. */
  if (!mc.isSmeltable(itemName)) {
    log(bot, `Cannot smelt ${itemName}. Hint: make sure you are smelting the 'raw' item.`);
    return false;
  }

  const furnaceRange = 16;
  const furnaceSearchRange = 48;
  let furnaceBlock = world.getNearestBlock(bot, "furnace", furnaceRange);
  if (!furnaceBlock) {
    // 1.7.0: ask world-memory (shared across bots/hosts) for a known furnace before placing a
    // new one -- the same reuse-before-place pattern craftRecipe() already uses for crafting
    // tables (Phase 26).
    const known = await worldMemory.findNearby("furnace", bot.entity.position, furnaceSearchRange);
    if (known) {
      await goToPosition(bot, known.x, known.y, known.z, 4);
      furnaceBlock = world.getNearestBlock(bot, "furnace", furnaceRange);
    }
  }
  if (!furnaceBlock) {
    const hasFurnace = world.getInventoryCounts(bot)["furnace"] > 0;
    if (hasFurnace) {
      const pos = world.getNearestFreeSpace(bot, 1, furnaceRange);
      await placeBlock(bot, "furnace", pos.x, pos.y, pos.z);
      furnaceBlock = world.getNearestBlock(bot, "furnace", furnaceRange);
    }
  }
  if (!furnaceBlock) {
    log(bot, `There is no furnace nearby and you have no furnace.`);
    return false;
  }
  if (bot.entity.position.distanceTo(furnaceBlock.position) > 4) {
    // Direct finding, 2026-12-04: same discarded-result gap as craftRecipe's crafting-table
    // approach -- a failed approach fell through to bot.openFurnace(), hanging the full 20s
    // mineflayer windowOpen timeout instead of failing fast. Bail out before pausing "unstuck",
    // so a failed approach never leaves that mode paused with nothing to resume it.
    if (!(await goToNearestBlock(bot, "furnace", 4, furnaceRange))) {
      log(bot, `Could not reach the furnace.`);
      return false;
    }
  }
  bot.modes.pause("unstuck");
  await bot.lookAt(furnaceBlock.position);

  const furnace = await bot.openFurnace(furnaceBlock);
  const input_item = furnace.inputItem();
  if (input_item && input_item.type !== mc.getItemId(bot, itemName) && input_item.count > 0) {
    log(bot, `The furnace is currently smelting ${mc.getItemName(bot, input_item.type)}.`);
    return false;
  }
  const inv_counts = world.getInventoryCounts(bot);
  if (!inv_counts[itemName] || inv_counts[itemName] < num) {
    log(bot, `You do not have enough ${itemName} to smelt.`);
    return false;
  }

  if (!furnace.fuelItem()) {
    const fuel = mc.getSmeltingFuel(bot);
    if (!fuel) {
      log(bot, `You have no fuel to smelt ${itemName}, you need coal, charcoal, or wood.`);
      return false;
    }
    const put_fuel = Math.ceil(num / mc.getFuelSmeltOutput(fuel.name));
    if (fuel.count < put_fuel) {
      log(bot, `You don't have enough ${fuel.name} to smelt ${num} ${itemName}; you need ${put_fuel}.`);
      return false;
    }
    // 1.7.0: putFuel() can reject a slot it considers already full (e.g. a maxed coal_block
    // stack, or a put_fuel amount over one stack for a low-efficiency fuel) even though
    // furnace.fuelItem() just read empty. Treat that as "proceed with whatever fuel is already
    // there" instead of aborting a smelt that may well have enough fuel already -- a genuinely
    // fuel-less furnace still fails below, at the real 11-second no-progress timeout, not here.
    try {
      await furnace.putFuel(fuel.type, null, put_fuel);
      log(bot, `Added ${put_fuel} ${mc.getItemName(bot, fuel.type)} to furnace fuel.`);
    } catch (err) {
      log(bot, `Could not add fuel (${err.message}) -- proceeding with whatever fuel the furnace already has.`);
    }
  }
  await furnace.putInput(mc.getItemId(bot, itemName), null, num);

  let total = 0;
  let smelted_item = null;
  await new Promise((resolve) => setTimeout(resolve, 200));
  let last_collected = Date.now();
  while (total < num) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    if (furnace.outputItem()) {
      smelted_item = await furnace.takeOutput();
      if (smelted_item) {
        total += smelted_item.count;
        last_collected = Date.now();
      }
    }
    if (Date.now() - last_collected > 11000) break;
    if (bot.interrupt_code) break;
  }
  if (furnace.inputItem()) await furnace.takeInput();
  if (furnace.fuelItem()) await furnace.takeFuel();
  await bot.closeWindow(furnace);
  // 1.7.0: no longer collects a furnace this call placed -- the identical "picks the utility
  // block back up immediately" anti-pattern Phase 26 already fixed for crafting tables; left
  // standing, it's a shared, reusable resource the worldMemory.findNearby() check above can find.

  if (total === 0) {
    log(bot, `Failed to smelt ${itemName}.`);
    return false;
  }
  if (total < num) {
    log(bot, `Only smelted ${total} ${mc.getItemName(bot, smelted_item.type)}.`);
    return false;
  }
  log(bot, `Successfully smelted ${itemName}, got ${total} ${mc.getItemName(bot, smelted_item.type)}.`);
  return true;
}

export async function clearNearestFurnace(bot) {
  /** Clears the nearest furnace of all items. */
  const furnaceBlock = world.getNearestBlock(bot, "furnace", 32);
  if (!furnaceBlock) {
    log(bot, `No furnace nearby to clear.`);
    return false;
  }
  if (bot.entity.position.distanceTo(furnaceBlock.position) > 4) {
    await goToNearestBlock(bot, "furnace", 4, 32);
  }
  const furnace = await bot.openFurnace(furnaceBlock);
  let smelted_item, input_item, fuel_item;
  if (furnace.outputItem()) smelted_item = await furnace.takeOutput();
  if (furnace.inputItem()) input_item = await furnace.takeInput();
  if (furnace.fuelItem()) fuel_item = await furnace.takeFuel();
  const smelted_name = smelted_item ? `${smelted_item.count} ${smelted_item.name}` : `0 smelted items`;
  const input_name = input_item ? `${input_item.count} ${input_item.name}` : `0 input items`;
  const fuel_name = fuel_item ? `${fuel_item.count} ${fuel_item.name}` : `0 fuel items`;
  log(bot, `Cleared furnace, received ${smelted_name}, ${input_name}, and ${fuel_name}.`);
  return true;
}

export async function attackNearest(bot, mobType, kill = true) {
  /** Attack the nearest mob of the given type. */
  bot.modes.pause("cowardice");
  if (["drowned", "cod", "salmon", "tropical_fish", "squid"].includes(mobType)) bot.modes.pause("self_preservation");
  try {
    const mob = world.getNearbyEntities(bot, 24).find((entity) => entity.name === mobType);
    if (mob) return await attackEntity(bot, mob, kill);
    log(bot, "Could not find any " + mobType + " to attack.");
    return false;
  } finally {
    bot.modes.unpause("cowardice");
    bot.modes.unpause("self_preservation");
  }
}

export async function attackEntity(bot, entity, kill = true) {
  /** Attack a specific entity. */
  const pos = entity.position;
  await equipHighestAttack(bot);

  if (!kill) {
    if (bot.entity.position.distanceTo(pos) > 5) await goToPosition(bot, pos.x, pos.y, pos.z);
    await bot.attack(entity);
    return true;
  }
  bot.pvp.attack(entity);
  // Real bug (found LIVE, not just by reading the code -- a first fix here checked
  // bot.entities[entity.id] instead, reasoning that unlike the radius-filtered
  // getNearbyEntities() it holds anything mineflayer is tracking regardless of distance... which
  // is exactly the problem: mineflayer drops an entity from bot.entities once the SERVER stops
  // sending it updates for being out of tracking range, not only on death, so teleporting a tanky
  // test husk 600 blocks away removed it from bot.entities the same way dying would have, and the
  // live run still reported a false kill). The real, unambiguous signal is mineflayer's own
  // "entityDead" event, fired specifically on a confirmed death, never on merely leaving range.
  let died = false;
  const onDead = (e) => { if (e === entity || e.id === entity.id) died = true; };
  bot.on("entityDead", onDead);
  try {
    while (!died && world.getNearbyEntities(bot, 24).includes(entity)) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      if (bot.interrupt_code) {
        bot.pvp.stop();
        return false;
      }
    }
  } finally {
    bot.removeListener("entityDead", onDead);
  }
  if (!died) {
    bot.pvp.stop();
    log(bot, `Lost track of ${entity.name}.`);
    return false;
  }
  log(bot, `Successfully killed ${entity.name}.`);
  recordMobKilled(entity.name);
  await pickupNearbyItems(bot);
  return true;
}

export async function defendSelf(bot, range = 9) {
  /** Defend yourself from all nearby hostile mobs until there are no more. */
  bot.modes.pause("self_defense");
  bot.modes.pause("cowardice");
  try {
    let attacked = false;
    let enemy = world.getNearestEntityWhere(bot, (entity) => mc.isHostile(entity), range);
    while (enemy) {
      await equipHighestAttack(bot);
      if (bot.entity.position.distanceTo(enemy.position) >= 4 && enemy.name !== "creeper" && enemy.name !== "phantom") {
        try {
          bot.pathfinder.setMovements(tuneMovements(bot, new Movements(bot)));
          await bot.pathfinder.goto(new pf.goals.GoalFollow(enemy, 3.5), true);
        } catch (err) {}
      }
      if (bot.entity.position.distanceTo(enemy.position) <= 2) {
        try {
          const retreatMovements = tuneMovements(bot, new Movements(bot));
          retreatMovements.canDig = false;
          bot.pathfinder.setMovements(retreatMovements);
          const inverted_goal = new pf.goals.GoalInvert(new pf.goals.GoalFollow(enemy, 2));
          await bot.pathfinder.goto(inverted_goal, true);
        } catch (err) {}
      }
      bot.pvp.attack(enemy);
      attacked = true;
      await new Promise((resolve) => setTimeout(resolve, 500));
      enemy = world.getNearestEntityWhere(bot, (entity) => mc.isHostile(entity), range);
      if (bot.interrupt_code) {
        bot.pvp.stop();
        return false;
      }
    }
    bot.pvp.stop();
    log(bot, attacked ? `Successfully defended self.` : `No enemies nearby to defend self from.`);
    return attacked;
  } finally {
    bot.modes.unpause("self_defense");
    bot.modes.unpause("cowardice");
  }
}

const MINING_CANDIDATE_POOL = 6;

// True if every one of the 6 face-adjacent neighbors is solid -- the block has no exposed face to
// approach from without digging a way in first. Real incident, Phase 44: a target fully encased
// like this can need the search to tunnel in within its own thinkTimeout budget, while a farther
// but exposed target of the same type is a trivial walk-up -- collectBlock() below tries exposed
// candidates first regardless of raw distance, closing by construction the specific live failure
// ("exposed stone is mined before nearer buried stone") a single-candidate, no-fallback fetch
// couldn't express.
export function isBlockBuried(bot, block) {
  const { x, y, z } = block.position;
  for (const [dx, dy, dz] of [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]) {
    const neighbor = bot.blockAt(new Vec3(x + dx, y + dy, z + dz));
    if (!neighbor || neighbor.boundingBox === "empty") return false;
  }
  return true;
}

// position can be undefined here -- confirmed live, Phase 44: mineflayer's own bot.findBlocks()
// calls this file's matching predicate with a provisional block during its internal section scan
// before a position is attached to it (stack trace: isBlockInSection -> bot.findBlocks ->
// collectBlock's own predicate), not just for confirmed final candidates. A block without a
// position yet simply can't be excluded by position at this stage -- it is NOT a bug in the
// exclude/failedPositions lists themselves, so treat it as "not excluded" rather than throw.
export const matchesPosition = (position, list) =>
  !!position && !!list?.some((p) => p.x === position.x && p.y === position.y && p.z === position.z);

export async function collectBlock(bot, blockType, num = 1, exclude = null) {
  /** Collect `num` of the given block type. */
  if (num < 1) {
    log(bot, `Invalid number of blocks to collect: ${num}.`);
    return false;
  }
  const blocktypes = [blockType];
  if (["coal", "diamond", "emerald", "iron", "gold", "lapis_lazuli", "redstone"].includes(blockType)) blocktypes.push(blockType + "_ore");
  if (blockType.endsWith("ore")) blocktypes.push("deepslate_" + blockType);
  if (blockType === "dirt") blocktypes.push("grass_block");
  if (blockType === "cobblestone") blocktypes.push("stone");
  const isLiquid = blockType === "lava" || blockType === "water";

  let collected = 0;
  const movements = tuneMovements(bot, new Movements(bot));
  movements.dontMineUnderFallingBlock = false;
  movements.dontCreateFlow = true;
  bot.collectBlock.movements = movements;
  const unsafeBlocks = ["obsidian"];
  const failedPositions = []; // positions a candidate attempt already threw on; never retried within this call

  for (let i = 0; i < num; i++) {
    const candidates = world.getNearestBlocksWhere(bot, (block) => {
      if (!blocktypes.includes(block.name)) return false;
      if (matchesPosition(block.position, exclude) || matchesPosition(block.position, failedPositions)) return false;
      if (isLiquid) return block.metadata === 0;
      return movements.safeToBreak(block) || unsafeBlocks.includes(block.name);
    }, 64, MINING_CANDIDATE_POOL)
      // getNearestBlocksWhere maps matched positions back through bot.blockAt() a second time;
      // defensive against a candidate going stale (block removed) in that gap, which would
      // otherwise reach isBlockBuried's position destructure below as null.
      .filter(Boolean);

    if (candidates.length === 0) {
      log(bot, collected === 0 ? `No ${blockType} nearby to collect.` : `No more ${blockType} nearby to collect.`);
      break;
    }
    candidates.sort((a, b) => Number(isBlockBuried(bot, a)) - Number(isBlockBuried(bot, b)));

    let success = false;
    let giveUp = false;
    for (const block of candidates) {
      await bot.tool.equipForBlock(block);
      if (isLiquid) {
        const bucket = bot.inventory.findInventoryItem("bucket");
        if (!bucket) {
          log(bot, `Don't have bucket to harvest ${blockType}.`);
          return false;
        }
        await bot.equip(bucket, "hand");
      }
      const itemId = bot.heldItem ? bot.heldItem.type : null;
      if (!block.canHarvest(itemId)) {
        log(bot, `Don't have right tools to harvest ${blockType}.`);
        return false;
      }
      try {
        if (isLiquid) {
          success = await useToolOnBlock(bot, "bucket", block);
        } else if (mc.mustCollectManually(blockType)) {
          await goToPosition(bot, block.position.x, block.position.y, block.position.z, 2);
          await bot.dig(block);
          await pickupNearbyItems(bot);
          success = true;
        } else {
          await bot.collectBlock.collect(block);
          success = true;
        }
        if (success) {
          collected++;
          await worldMemory.forgetSighting(block.name, block.position);
        }
        await autoLight(bot);
      } catch (err) {
        if (err.name === "NoChests") {
          log(bot, `Failed to collect ${blockType}: Inventory full, no place to deposit.`);
          giveUp = true;
          break;
        }
        failedPositions.push(block.position);
        continue;
      }
      break;
    }
    if (giveUp) break;
    if (!success) log(bot, `Failed to collect ${blockType}: no reachable candidate found.`);
    if (bot.interrupt_code) break;
  }
  log(bot, `Collected ${collected} ${blockType}.`);
  return collected > 0;
}

export async function pickupNearbyItems(bot) {
  /** Pick up all nearby dropped items. */
  const distance = 8;
  const getNearestItem = (b) => b.nearestEntity((entity) => entity.name === "item" && b.entity.position.distanceTo(entity.position) < distance);
  let nearestItem = getNearestItem(bot);
  let pickedUp = 0;
  while (nearestItem) {
    const movements = tuneMovements(bot, new Movements(bot));
    movements.canDig = false;
    bot.pathfinder.setMovements(movements);
    await goToGoal(bot, new pf.goals.GoalFollow(nearestItem, 1));
    await new Promise((resolve) => setTimeout(resolve, 200));
    const prev = nearestItem;
    nearestItem = getNearestItem(bot);
    if (prev === nearestItem) break;
    pickedUp++;
  }
  log(bot, `Picked up ${pickedUp} items.`);
  return true;
}

export async function breakBlockAt(bot, x, y, z) {
  /** Break the block at the given position with the currently best-equipped tool. */
  if (x == null || y == null || z == null) throw new Error("Invalid position to break block at.");
  const block = bot.blockAt(Vec3(x, y, z));
  if (block.name === "air" || block.name === "water" || block.name === "lava") {
    log(bot, `Skipping block at x:${x.toFixed(1)}, y:${y.toFixed(1)}, z:${z.toFixed(1)} because it is ${block.name}.`);
    return false;
  }
  if (bot.modes.isOn("cheat")) {
    bot.chat("/setblock " + Math.floor(x) + " " + Math.floor(y) + " " + Math.floor(z) + " air");
    log(bot, `Used /setblock to break block at ${x}, ${y}, ${z}.`);
    await worldMemory.forgetSighting(block.name, block.position);
    return true;
  }
  if (bot.entity.position.distanceTo(block.position) > 4.5) {
    const pos = block.position;
    const movements = tuneMovements(bot, new Movements(bot));
    movements.canPlaceOn = false;
    movements.allow1by1towers = false;
    bot.pathfinder.setMovements(movements);
    await goToGoal(bot, new pf.goals.GoalNear(pos.x, pos.y, pos.z, 4));
  }
  if (bot.game.gameMode !== "creative") {
    await bot.tool.equipForBlock(block);
    const itemId = bot.heldItem ? bot.heldItem.type : null;
    if (!block.canHarvest(itemId)) {
      log(bot, `Don't have right tools to break ${block.name}.`);
      return false;
    }
  }
  await bot.dig(block, true);
  log(bot, `Broke ${block.name} at x:${x.toFixed(1)}, y:${y.toFixed(1)}, z:${z.toFixed(1)}.`);
  await worldMemory.forgetSighting(block.name, block.position);
  return true;
}

export async function placeBlock(bot, blockType, x, y, z, placeOn = "bottom", dontCheat = false) {
  /** Place the given block type at the given position, building off an adjacent block. */
  const placedBlockType = blockType; // the cheat branch below mutates blockType (facing suffixes); keep the clean name for the metric
  const target_dest = new Vec3(Math.floor(x), Math.floor(y), Math.floor(z));

  if (blockType === "air") {
    log(bot, `Placing air (removing block) at ${target_dest}.`);
    return await breakBlockAt(bot, x, y, z);
  }

  // Real gap found porting tests/live.test.mjs's own "won't set a furnace on a chest lid"
  // scenario (MINECRAFT_BOTS_RESTART_PLAN.md Phase 36): nothing here ever checked shelter.js's own
  // access-blocking rule before placing, so a solid block landed on a chest's lid, a bed's last
  // approach cell, or a shelter's only doorway exactly as freely as anywhere else.
  const blocked = wouldBlockAccess(bot, target_dest, blockType);
  if (blocked) {
    log(bot, `Cannot place ${blockType} at ${target_dest}: that would block ${blocked.reason} ${blocked.fixture} at ${blocked.at}.`);
    return false;
  }

  if (bot.modes.isOn("cheat") && !dontCheat) {
    if (bot.restrict_to_inventory) {
      const block = bot.inventory.findInventoryItem(blockType);
      if (!block) {
        log(bot, `Cannot place ${blockType}, you are restricted to your current inventory.`);
        return false;
      }
    }
    const face = placeOn === "north" ? "south" : placeOn === "south" ? "north" : placeOn === "east" ? "west" : "east";
    if (blockType.includes("torch") && placeOn !== "bottom") {
      blockType = blockType.replace("torch", "wall_torch");
      if (placeOn !== "side" && placeOn !== "top") blockType += `[facing=${face}]`;
    }
    if (blockType.includes("button") || blockType === "lever") {
      blockType += placeOn === "top" ? `[face=ceiling]` : placeOn === "bottom" ? `[face=floor]` : `[facing=${face}]`;
    }
    if (blockType === "ladder" || blockType === "repeater" || blockType === "comparator") blockType += `[facing=${face}]`;
    if (blockType.includes("stairs")) blockType += `[facing=${face}]`;
    bot.chat("/setblock " + Math.floor(x) + " " + Math.floor(y) + " " + Math.floor(z) + " " + blockType);
    if (blockType.includes("door")) bot.chat("/setblock " + Math.floor(x) + " " + Math.floor(y + 1) + " " + Math.floor(z) + " " + blockType + "[half=upper]");
    if (blockType.includes("bed")) bot.chat("/setblock " + Math.floor(x) + " " + Math.floor(y) + " " + Math.floor(z - 1) + " " + blockType + "[part=head]");
    log(bot, `Used /setblock to place ${blockType} at ${target_dest}.`);
    recordBlockPlaced(placedBlockType);
    return true;
  }

  let item_name = blockType;
  if (item_name == "redstone_wire") item_name = "redstone";
  else if (item_name === "water") item_name = "water_bucket";
  else if (item_name === "lava") item_name = "lava_bucket";
  let block_item = bot.inventory.findInventoryItem(item_name);
  if (!block_item && bot.game.gameMode === "creative" && !bot.restrict_to_inventory) {
    await bot.creative.setInventorySlot(36, mc.makeItem(bot, item_name, 1));
    block_item = bot.inventory.findInventoryItem(item_name);
  }
  if (!block_item) {
    log(bot, `Don't have any ${item_name} to place.`);
    return false;
  }

  const targetBlock = bot.blockAt(target_dest);
  if (targetBlock.name === blockType || (targetBlock.name === "grass_block" && blockType === "dirt")) {
    log(bot, `${blockType} already at ${targetBlock.position}.`);
    return false;
  }
  const empty_blocks = ["air", "water", "lava", "grass", "short_grass", "tall_grass", "snow", "dead_bush", "fern"];
  if (!empty_blocks.includes(targetBlock.name)) {
    log(bot, `${targetBlock.name} in the way at ${targetBlock.position}.`);
    const removed = await breakBlockAt(bot, x, y, z);
    if (!removed) {
      log(bot, `Cannot place ${blockType} at ${targetBlock.position}: block in the way.`);
      return false;
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  let buildOffBlock = null;
  let faceVec = null;
  const dir_map = {
    top: Vec3(0, 1, 0), bottom: Vec3(0, -1, 0), north: Vec3(0, 0, -1),
    south: Vec3(0, 0, 1), east: Vec3(1, 0, 0), west: Vec3(-1, 0, 0),
  };
  let dirs = [];
  if (placeOn === "side") {
    dirs.push(dir_map["north"], dir_map["south"], dir_map["east"], dir_map["west"]);
  } else if (dir_map[placeOn] !== undefined) {
    dirs.push(dir_map[placeOn]);
  } else {
    dirs.push(dir_map["bottom"]);
    log(bot, `Unknown placeOn value "${placeOn}". Defaulting to bottom.`);
  }
  dirs.push(...Object.values(dir_map).filter((d) => !dirs.includes(d)));

  for (const d of dirs) {
    const block = bot.blockAt(target_dest.plus(d));
    if (!empty_blocks.includes(block.name)) {
      buildOffBlock = block;
      faceVec = new Vec3(-d.x, -d.y, -d.z);
      break;
    }
  }
  if (!buildOffBlock) {
    log(bot, `Cannot place ${blockType} at ${targetBlock.position}: nothing to place on.`);
    return false;
  }

  const pos = bot.entity.position;
  const pos_above = pos.plus(Vec3(0, 1, 0));
  const dont_move_for = ["torch", "redstone_torch", "redstone", "lever", "button", "rail", "detector_rail",
    "powered_rail", "activator_rail", "tripwire_hook", "tripwire", "water_bucket", "string"];
  if (!dont_move_for.includes(item_name) && (pos.distanceTo(targetBlock.position) < 1.1 || pos_above.distanceTo(targetBlock.position) < 1.1)) {
    const goal = new pf.goals.GoalNear(targetBlock.position.x, targetBlock.position.y, targetBlock.position.z, 2);
    const inverted_goal = new pf.goals.GoalInvert(goal);
    const backAwayMovements = tuneMovements(bot, new Movements(bot));
    backAwayMovements.canDig = false;
    bot.pathfinder.setMovements(backAwayMovements);
    await bot.pathfinder.goto(inverted_goal);
  }
  if (bot.entity.position.distanceTo(targetBlock.position) > 4.5) {
    const pos2 = targetBlock.position;
    bot.pathfinder.setMovements(tuneMovements(bot, new Movements(bot)));
    await goToGoal(bot, new pf.goals.GoalNear(pos2.x, pos2.y, pos2.z, 4));
  }

  try {
    if (item_name.includes("bucket")) {
      await useToolOnBlock(bot, item_name, buildOffBlock);
    } else {
      await bot.equip(block_item, "hand");
      await bot.lookAt(buildOffBlock.position.offset(0.5, 0.5, 0.5));
      await bot.placeBlock(buildOffBlock, faceVec);
      log(bot, `Placed ${blockType} at ${target_dest}.`);
      recordBlockPlaced(placedBlockType);
      await new Promise((resolve) => setTimeout(resolve, 200));
      return true;
    }
  } catch (err) {
    log(bot, `Failed to place ${blockType} at ${target_dest}.`);
    return false;
  }
}

export async function equip(bot, itemName) {
  /** Equip the given item to its proper body part by exact name. For "the best", use equipment.js's equipBestArmor/equipBestWeapon instead. */
  if (itemName === "hand") {
    await bot.unequip("hand");
    log(bot, `Unequipped hand.`);
    return true;
  }
  let item = bot.inventory.slots.find((slot) => slot && slot.name === itemName);
  if (!item) {
    if (bot.game.gameMode === "creative") {
      await bot.creative.setInventorySlot(36, mc.makeItem(bot, itemName, 1));
      item = bot.inventory.findInventoryItem(itemName);
    } else {
      log(bot, `You do not have any ${itemName} to equip.`);
      return false;
    }
  }
  if (itemName.includes("leggings")) await bot.equip(item, "legs");
  else if (itemName.includes("boots")) await bot.equip(item, "feet");
  else if (itemName.includes("helmet")) await bot.equip(item, "head");
  else if (itemName.includes("chestplate") || itemName.includes("elytra")) await bot.equip(item, "torso");
  else if (itemName.includes("shield")) await bot.equip(item, "off-hand");
  else await bot.equip(item, "hand");
  log(bot, `Equipped ${itemName}.`);
  return true;
}

export async function discard(bot, itemName, num = -1) {
  /** Discard (toss) the given item. */
  let discarded = 0;
  while (true) {
    const item = bot.inventory.findInventoryItem(itemName);
    if (!item) break;
    const to_discard = num === -1 ? item.count : Math.min(num - discarded, item.count);
    await bot.toss(item.type, null, to_discard);
    discarded += to_discard;
    if (num !== -1 && discarded >= num) break;
  }
  if (discarded === 0) {
    log(bot, `You do not have any ${itemName} to discard.`);
    return false;
  }
  log(bot, `Discarded ${discarded} ${itemName}.`);
  return true;
}

// Direct request, 2026-11-27: chest lookups now reach CHEST_SEARCH_RADIUS (the archived fleet's
// own tuned value, actions.js 1.106.0 -- its header: "bots gave up on chests well within walking
// distance" at the old 32-block default), and a search that just came up empty is remembered
// briefly so an immediate retry from the same spot doesn't re-scan for nothing -- same spirit as
// the archived fleet's own short-lived CHEST_MISS_RADIUS cache (action-crafting.js), rebuilt here
// in-process (no persistent file -- this project's own "bounded, reset on restart" memory
// philosophy, see index.js's header) since a stale chest-miss is cheap to recover from on the next
// decision tick regardless.
const CHEST_SEARCH_RADIUS = 128;
const CHEST_MISS_TTL_MS = 60_000;
const chestMissCache = new Map(); // "x,y,z" (rounded searcher position) -> expiry timestamp
function chestMissKey(pos) { return `${Math.round(pos.x)},${Math.round(pos.y)},${Math.round(pos.z)}`; }
function findNearestChest(bot) {
  const key = chestMissKey(bot.entity.position);
  const missUntil = chestMissCache.get(key);
  if (missUntil !== undefined && Date.now() < missUntil) return null;
  const chest = world.getNearestBlock(bot, "chest", CHEST_SEARCH_RADIUS);
  if (!chest) chestMissCache.set(key, Date.now() + CHEST_MISS_TTL_MS);
  else chestMissCache.delete(key);
  return chest;
}

// 1.6.0: putInChest/takeFromChest need every chest nearby, not just the one closest, to rank
// candidates by contents (world-memory.js's rankStoreChests()) -- shares the same miss-cache as
// findNearestChest() above (same question, "is there anything chest-shaped near here at all",
// just answered with a list instead of a single block).
function findNearbyChests(bot, count = 20) {
  const key = chestMissKey(bot.entity.position);
  const missUntil = chestMissCache.get(key);
  if (missUntil !== undefined && Date.now() < missUntil) return [];
  const chests = world.getNearestBlocksWhere(bot, (b) => b.name === "chest" || b.name === "trapped_chest", CHEST_SEARCH_RADIUS, count);
  if (chests.length === 0) chestMissCache.set(key, Date.now() + CHEST_MISS_TTL_MS);
  else chestMissCache.delete(key);
  return chests;
}

// 1.6.0: after any real chest interaction, tells the model (via a plain log line, the same
// channel every other narration here uses) when the chest it just touched shares an item family
// with another known chest nearby -- the archive's own consolidationHint, surfaced as text
// instead of a separate pending-plan object, since nothing in this architecture polls for one.
async function noteConsolidationIfAny(bot, position) {
  try {
    const known = await worldMemory.getKnownChests();
    const plan = worldMemory.findConsolidation(known, position, CHEST_SEARCH_RADIUS, { involving: worldMemory.chestKey(position) });
    if (plan) {
      log(bot, `Notice: ${plan.from.total} ${plan.family} at x:${plan.from.position.x}, y:${plan.from.position.y}, z:${plan.from.position.z} could be moved in with the larger pile at x:${plan.to.position.x}, y:${plan.to.position.y}, z:${plan.to.position.z} -- !consolidateChests().`);
    }
  } catch (err) {
    console.error(`[${bot.username}] failed to check chest consolidation:`, err.message);
  }
}

export async function putInChest(bot, itemName, num = -1) {
  /** Put the given item in a chest nearby, preferring one already holding this item or its family over the nearest empty one. */
  const item = bot.inventory.findInventoryItem(itemName);
  if (!item) {
    log(bot, `You do not have any ${itemName} to put in the chest.`);
    return false;
  }
  const to_put = num === -1 ? item.count : Math.min(num, item.count);

  const localChests = findNearbyChests(bot);
  if (localChests.length === 0) {
    log(bot, `Could not find a chest nearby.`);
    return false;
  }
  const known = await worldMemory.getKnownChests();
  const ranked = worldMemory.rankStoreChests(known, localChests.map((b) => b.position), itemName, bot.entity.position, CHEST_SEARCH_RADIUS);

  for (const candidate of ranked.slice(0, worldMemory.STORE_CANDIDATE_LIMIT)) {
    const pos = candidate.position;
    const block = bot.blockAt(new Vec3(pos.x, pos.y, pos.z));
    if (!block || (block.name !== "chest" && block.name !== "trapped_chest")) continue;
    await goToPosition(bot, pos.x, pos.y, pos.z, 2);
    let chestContainer;
    try {
      chestContainer = await bot.openContainer(block);
    } catch {
      continue;
    }
    try {
      await chestContainer.deposit(item.type, null, to_put);
      await worldMemory.recordChestSnapshot(pos, chestContainer.containerItems(), chestContainer.inventoryStart);
      log(bot, `Successfully put ${to_put} ${itemName} in the chest.`);
      return true;
    } catch (err) {
      log(bot, `The chest at x:${pos.x}, y:${pos.y}, z:${pos.z} couldn't take it: ${err.message}.`);
    } finally {
      await chestContainer.close();
    }
  }
  log(bot, `Could not find a chest with room nearby.`);
  return false;
}

export async function takeFromChest(bot, itemName, num = -1) {
  /** Take the given item from a chest nearby, preferring one already known to hold it, potentially from multiple slots. */
  const localChests = findNearbyChests(bot);
  if (localChests.length === 0) {
    log(bot, `Could not find a chest nearby.`);
    return false;
  }
  const known = await worldMemory.getKnownChests();
  const ranked = worldMemory.rankStoreChests(known, localChests.map((b) => b.position), itemName, bot.entity.position, CHEST_SEARCH_RADIUS);

  for (const candidate of ranked.slice(0, worldMemory.STORE_CANDIDATE_LIMIT)) {
    const pos = candidate.position;
    const block = bot.blockAt(new Vec3(pos.x, pos.y, pos.z));
    if (!block || (block.name !== "chest" && block.name !== "trapped_chest")) continue;
    await goToPosition(bot, pos.x, pos.y, pos.z, 2);
    let chestContainer;
    try {
      chestContainer = await bot.openContainer(block);
    } catch {
      continue;
    }
    try {
      const matchingItems = chestContainer.containerItems().filter((item) => item.name === itemName);
      if (matchingItems.length === 0) continue; // a stale/emptied-since snapshot -- try the next candidate
      const totalAvailable = matchingItems.reduce((sum, item) => sum + item.count, 0);
      let remaining = num === -1 ? totalAvailable : Math.min(num, totalAvailable);
      let totalTaken = 0;
      for (const item of matchingItems) {
        if (remaining <= 0) break;
        const toTakeFromSlot = Math.min(remaining, item.count);
        await chestContainer.withdraw(item.type, null, toTakeFromSlot);
        totalTaken += toTakeFromSlot;
        remaining -= toTakeFromSlot;
      }
      await worldMemory.recordChestSnapshot(pos, chestContainer.containerItems(), chestContainer.inventoryStart);
      if (totalTaken > 0) {
        log(bot, `Successfully took ${totalTaken} ${itemName} from the chest.`);
        return true;
      }
    } finally {
      await chestContainer.close();
    }
  }
  log(bot, `Could not find any ${itemName} in a chest nearby.`);
  return false;
}

export async function viewChest(bot) {
  /** View the contents of the nearest chest. */
  const chest = findNearestChest(bot);
  if (!chest) {
    log(bot, `Could not find a chest nearby.`);
    return false;
  }
  // Direct finding, 2026-12-04: this call's result was discarded -- a failed approach fell
  // straight through to bot.openContainer(), hanging the full 20s mineflayer windowOpen timeout
  // instead of failing fast.
  if (!(await goToPosition(bot, chest.position.x, chest.position.y, chest.position.z, 2))) {
    log(bot, `Could not reach the chest at ${chest.position}.`);
    return false;
  }
  const chestContainer = await bot.openContainer(chest);
  const items = chestContainer.containerItems();
  if (items.length === 0) {
    log(bot, `The chest is empty.`);
  } else {
    log(bot, `The chest contains:`);
    for (const item of items) log(bot, `${item.count} ${item.name}`);
  }
  await worldMemory.recordChestSnapshot(chest.position, items, chestContainer.inventoryStart);
  await chestContainer.close();
  await noteConsolidationIfAny(bot, chest.position);
  return true;
}

export async function consolidateChests(bot) {
  /** Find one item family split across two known chests nearby and move the smaller pile into the larger, in whole stacks. */
  const known = await worldMemory.getKnownChests();
  const plan = worldMemory.findConsolidation(known, bot.entity.position, CHEST_SEARCH_RADIUS);
  if (!plan) {
    log(bot, `No two known chests nearby hold the same kind of thing.`);
    return false;
  }
  const names = Object.keys(plan.from.items);
  if (bot.inventory.emptySlotCount() < 2) {
    log(bot, `No free slots to carry anything between chests.`);
    return false;
  }
  const heldIn = (items, type) => items.filter((i) => i.type === type).reduce((n, i) => n + i.count, 0);

  await goToPosition(bot, plan.from.position.x, plan.from.position.y, plan.from.position.z, 2);
  const fromBlock = bot.blockAt(new Vec3(plan.from.position.x, plan.from.position.y, plan.from.position.z));
  if (!fromBlock || (fromBlock.name !== "chest" && fromBlock.name !== "trapped_chest")) {
    log(bot, `There's no chest at x:${plan.from.position.x}, y:${plan.from.position.y}, z:${plan.from.position.z} anymore.`);
    return false;
  }
  const fromContainer = await bot.openContainer(fromBlock);
  const own = new Map(); // type -> { name, mine }: what she held herself beforehand is never moved
  let carried = 0;
  try {
    const totals = new Map();
    for (const item of fromContainer.containerItems()) {
      if (!names.includes(item.name)) continue;
      const entry = totals.get(item.type) ?? { name: item.name, count: 0, stackSize: item.stackSize ?? 64 };
      entry.count += item.count;
      totals.set(item.type, entry);
    }
    let room = Math.min(bot.inventory.emptySlotCount() - 1, plan.to.freeSlots ?? Infinity);
    for (const [type, { name, count, stackSize }] of totals) {
      if (room < 1) break;
      const take = Math.min(count, room * stackSize);
      own.set(type, { name, mine: heldIn(bot.inventory.items(), type) });
      await fromContainer.withdraw(type, null, take);
      carried += take;
      room -= Math.ceil(take / stackSize);
    }
    await worldMemory.recordChestSnapshot(plan.from.position, fromContainer.containerItems(), fromContainer.inventoryStart);
  } finally {
    await fromContainer.close();
  }
  if (!carried) {
    log(bot, `The chest at x:${plan.from.position.x}, y:${plan.from.position.y}, z:${plan.from.position.z} had none of its ${plan.family} left to move.`);
    return false;
  }

  await goToPosition(bot, plan.to.position.x, plan.to.position.y, plan.to.position.z, 2);
  const toBlock = bot.blockAt(new Vec3(plan.to.position.x, plan.to.position.y, plan.to.position.z));
  if (!toBlock || (toBlock.name !== "chest" && toBlock.name !== "trapped_chest")) {
    log(bot, `Took ${carried} ${plan.family} but the chest at x:${plan.to.position.x}, y:${plan.to.position.y}, z:${plan.to.position.z} is gone now.`);
    return false;
  }
  const toContainer = await bot.openContainer(toBlock);
  let stored = 0;
  try {
    const existing = new Map();
    for (const item of toContainer.containerItems()) {
      if (!own.has(item.type)) continue;
      const entry = existing.get(item.type) ?? { count: 0, slots: 0, stackSize: item.stackSize ?? 64 };
      entry.count += item.count;
      entry.slots++;
      existing.set(item.type, entry);
    }
    for (const [type, { count, slots, stackSize }] of existing) {
      const stacks = Math.ceil(count / stackSize);
      if (slots === stacks || bot.inventory.emptySlotCount() < stacks) continue; // already in whole stacks, or no room to lift them
      await toContainer.withdraw(type, null, count);
    }
    for (const [type, { name, mine }] of own) {
      const put = heldIn(bot.inventory.items(), type) - mine;
      if (put < 1) continue;
      try {
        await toContainer.deposit(type, null, put);
        stored += put;
      } catch (err) {
        log(bot, `Couldn't put ${name} into the chest at x:${plan.to.position.x}, y:${plan.to.position.y}, z:${plan.to.position.z}: ${err.message}.`);
        break;
      }
    }
    await worldMemory.recordChestSnapshot(plan.to.position, toContainer.containerItems(), toContainer.inventoryStart);
  } finally {
    await toContainer.close();
  }
  if (!stored) {
    log(bot, `Took ${carried} ${plan.family} but couldn't put them in with the rest.`);
    return false;
  }
  log(bot, `Moved ${carried} ${plan.family} from the chest at x:${plan.from.position.x}, y:${plan.from.position.y}, z:${plan.from.position.z} in with the rest at x:${plan.to.position.x}, y:${plan.to.position.y}, z:${plan.to.position.z}.`);
  return true;
}

export async function consume(bot, itemName = "") {
  /** Eat/drink the given item. */
  let item, name;
  if (itemName) {
    item = bot.inventory.findInventoryItem(itemName);
    name = itemName;
  }
  if (!item) {
    log(bot, `You do not have any ${name} to eat.`);
    return false;
  }
  await bot.equip(item, "hand");
  await bot.consume();
  log(bot, `Consumed ${item.name}.`);
  return true;
}

export async function giveToPlayer(bot, itemType, username, num = 1) {
  /** Give one of the specified item to the specified player. */
  if (bot.username === username) {
    log(bot, `You cannot give items to yourself.`);
    return false;
  }
  const player = bot.players[username]?.entity;
  if (!player) {
    log(bot, `Could not find ${username}.`);
    return false;
  }
  await goToPlayer(bot, username, 3);
  if (bot.entity.position.y < player.position.y - 1) {
    await goToPlayer(bot, username, 1);
  }
  if (bot.entity.position.distanceTo(player.position) < 2) {
    let too_close = true;
    const start_moving_away = Date.now();
    await moveAwayFromEntity(bot, player, 2);
    while (too_close && !bot.interrupt_code) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      too_close = bot.entity.position.distanceTo(player.position) < 5;
      if (too_close) await moveAwayFromEntity(bot, player, 5);
      if (Date.now() - start_moving_away > 3000) break;
    }
    if (too_close) {
      log(bot, `Failed to give ${itemType} to ${username}, too close.`);
      return false;
    }
  }

  await bot.lookAt(player.position);
  if (await discard(bot, itemType, num)) {
    let given = false;
    bot.once("playerCollect", (collector) => {
      if (collector.username === username) {
        log(bot, `${username} received ${itemType}.`);
        given = true;
      }
    });
    const start = Date.now();
    while (!given && !bot.interrupt_code) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      if (given) return true;
      if (Date.now() - start > 3000) break;
    }
  }
  log(bot, `Failed to give ${itemType} to ${username}, it was never received.`);
  return false;
}

export async function goToGoal(bot, goal) {
  /** Navigate to the given goal, preferring a non-destructive path, using doors along the way. */
  const nonDestructiveMovements = tuneMovements(bot, new Movements(bot));
  for (const block of ["glass", "glass_pane"]) {
    nonDestructiveMovements.blocksCantBreak.add(mc.getBlockId(bot, block));
  }
  nonDestructiveMovements.placeCost = 2;
  nonDestructiveMovements.canDig = false;

  const destructiveMovements = tuneMovements(bot, new Movements(bot));
  let final_movements = destructiveMovements;

  const pathfind_timeout = 1000;
  if ((await bot.pathfinder.getPathTo(nonDestructiveMovements, goal, pathfind_timeout)).status === "success") {
    final_movements = nonDestructiveMovements;
    log(bot, `Found non-destructive path.`);
  } else if ((await bot.pathfinder.getPathTo(destructiveMovements, goal, pathfind_timeout)).status === "success") {
    log(bot, `Found destructive path.`);
  } else {
    log(bot, `Path not found, but attempting to navigate anyway using destructive movements.`);
  }

  const doorCheckInterval = startDoorInterval(bot);
  bot.pathfinder.setMovements(final_movements);
  try {
    await bot.pathfinder.goto(goal);
    clearInterval(doorCheckInterval);
    return true;
  } catch (err) {
    clearInterval(doorCheckInterval);
    throw err;
  }
}

let _doorInterval = null;
function startDoorInterval(bot) {
  /** Helper interval that opens nearby doors if the bot is stuck. */
  if (_doorInterval) clearInterval(_doorInterval);
  let prev_pos = bot.entity.position.clone();
  let prev_check = Date.now();
  let stuck_time = 0;

  const doorCheckInterval = setInterval(() => {
    const now = Date.now();
    if (bot.entity.position.distanceTo(prev_pos) >= 0.1) {
      stuck_time = 0;
    } else {
      stuck_time += now - prev_check;
    }
    if (stuck_time > 1200) {
      const positions = [
        bot.entity.position.clone(),
        bot.entity.position.offset(0, 0, 1),
        bot.entity.position.offset(0, 0, -1),
        bot.entity.position.offset(1, 0, 0),
        bot.entity.position.offset(-1, 0, 0),
      ];
      positions.push(...positions.map((p) => p.offset(0, 1, 0)));
      positions.push(bot.entity.position.offset(0, 2, 0));
      positions.push(bot.entity.position.offset(0, -1, 0));

      let currentIndex = positions.length;
      while (currentIndex != 0) {
        const randomIndex = Math.floor(Math.random() * currentIndex);
        currentIndex--;
        [positions[currentIndex], positions[randomIndex]] = [positions[randomIndex], positions[currentIndex]];
      }
      for (const position of positions) {
        const block = bot.blockAt(position);
        if (block && block.name && !block.name.includes("iron") &&
          (block.name.includes("door") || block.name.includes("fence_gate") || block.name.includes("trapdoor"))) {
          bot.activateBlock(block);
          break;
        }
      }
      stuck_time = 0;
    }
    prev_pos = bot.entity.position.clone();
    prev_check = now;
  }, 200);
  _doorInterval = doorCheckInterval;
  return doorCheckInterval;
}

export async function goToPosition(bot, x, y, z, min_distance = 2) {
  /** Navigate to the given position. */
  if (x == null || y == null || z == null) {
    log(bot, `Missing coordinates, given x:${x} y:${y} z:${z}`);
    return false;
  }
  if (bot.modes.isOn("cheat")) {
    bot.chat("/tp @s " + x + " " + y + " " + z);
    log(bot, `Teleported to ${x}, ${y}, ${z}.`);
    return true;
  }

  const checkDigProgress = () => {
    if (bot.targetDigBlock) {
      const targetBlock = bot.targetDigBlock;
      const itemId = bot.heldItem ? bot.heldItem.type : null;
      if (!targetBlock.canHarvest(itemId)) {
        log(bot, `Pathfinding stopped: Cannot break ${targetBlock.name} with current tools.`);
        bot.pathfinder.stop();
        bot.stopDigging();
      }
    }
  };
  const progressInterval = setInterval(checkDigProgress, 1000);
  try {
    await goToGoal(bot, new pf.goals.GoalNear(x, y, z, min_distance));
    clearInterval(progressInterval);
    const distance = bot.entity.position.distanceTo(new Vec3(x, y, z));
    if (distance <= min_distance + 1) {
      log(bot, `You have reached at ${x}, ${y}, ${z}.`);
      return true;
    }
    log(bot, `Unable to reach ${x}, ${y}, ${z}, you are ${Math.round(distance)} blocks away.`);
    return false;
  } catch (err) {
    log(bot, `Pathfinding stopped: ${err.message}.`);
    clearInterval(progressInterval);
    return false;
  }
}

export async function goToNearestBlock(bot, blockType, min_distance = 2, range = 64) {
  /** Navigate to the nearest block of the given type. */
  const MAX_RANGE = 512;
  if (range > MAX_RANGE) {
    log(bot, `Maximum search range capped at ${MAX_RANGE}. `);
    range = MAX_RANGE;
  }
  let block = null;
  if (blockType === "water" || blockType === "lava") {
    let blocks = world.getNearestBlocksWhere(bot, (b) => b.name === blockType && b.metadata === 0, range, 1);
    if (blocks.length === 0) {
      log(bot, `Could not find any source ${blockType} in ${range} blocks, looking for uncollectable flowing instead...`);
      blocks = world.getNearestBlocksWhere(bot, (b) => b.name === blockType, range, 1);
    }
    block = blocks[0];
  } else {
    block = world.getNearestBlock(bot, blockType, range);
  }
  if (!block) {
    log(bot, `Could not find any ${blockType} in ${range} blocks.`);
    return false;
  }
  log(bot, `Found ${blockType} at ${block.position}. Navigating...`);
  // Direct finding, 2026-12-04: this always returned true regardless of whether goToPosition
  // actually got there -- confirmed live, a container/table/furnace caller that interacts right
  // after this call with no reachability check of its own (craftRecipe/smeltItem/viewChest) would
  // then hang the full 20s mineflayer windowOpen timeout on fresh, harder terrain instead of
  // failing fast with a clear reason. Propagate the real result.
  return await goToPosition(bot, block.position.x, block.position.y, block.position.z, min_distance);
}

export async function goToNearestEntity(bot, entityType, min_distance = 2, range = 64) {
  /** Navigate to the nearest entity of the given type. */
  const entity = world.getNearestEntityWhere(bot, (e) => e.name === entityType, range);
  if (!entity) {
    log(bot, `Could not find any ${entityType} in ${range} blocks.`);
    return false;
  }
  const distance = bot.entity.position.distanceTo(entity.position);
  log(bot, `Found ${entityType} ${distance} blocks away.`);
  await goToPosition(bot, entity.position.x, entity.position.y, entity.position.z, min_distance);
  return true;
}

export async function goToPlayer(bot, username, distance = 3) {
  /** Navigate to the given player. */
  if (bot.username === username) {
    log(bot, `You are already at ${username}.`);
    return true;
  }
  if (bot.modes.isOn("cheat")) {
    bot.chat("/tp @s " + username);
    log(bot, `Teleported to ${username}.`);
    return true;
  }
  bot.modes.pause("self_defense");
  bot.modes.pause("cowardice");
  try {
    const player = bot.players[username]?.entity;
    if (!player) {
      log(bot, `Could not find ${username}.`);
      return false;
    }
    distance = Math.max(distance, 0.5);
    const goal = new pf.goals.GoalFollow(player, distance);
    await goToGoal(bot, goal, true);
    log(bot, `You have reached ${username}.`);
    return true;
  } finally {
    bot.modes.unpause("self_defense");
    bot.modes.unpause("cowardice");
  }
}

export async function followPlayer(bot, username, distance = 4) {
  /** Follow the given player endlessly until interrupted. */
  const player = bot.players[username]?.entity;
  if (!player) return false;

  const move = tuneMovements(bot, new Movements(bot));
  move.digCost = 10;
  bot.pathfinder.setMovements(move);
  let doorCheckInterval = startDoorInterval(bot);

  bot.pathfinder.setGoal(new pf.goals.GoalFollow(player, distance), true);
  log(bot, `You are now actively following player ${username}.`);

  while (!bot.interrupt_code) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    const distance_from_player = bot.entity.position.distanceTo(player.position);
    const teleport_distance = 100;
    const ignore_modes_distance = 30;
    const nearby_distance = distance + 2;

    if (distance_from_player > teleport_distance && bot.modes.isOn("cheat")) {
      await goToPlayer(bot, username);
    } else if (distance_from_player > ignore_modes_distance) {
      bot.modes.pause("item_collecting");
      bot.modes.pause("hunting");
      bot.modes.pause("torch_placing");
    } else if (distance_from_player <= ignore_modes_distance) {
      bot.modes.unpause("item_collecting");
      bot.modes.unpause("hunting");
      bot.modes.unpause("torch_placing");
    }

    if (distance_from_player <= nearby_distance) {
      clearInterval(doorCheckInterval);
      doorCheckInterval = null;
      bot.modes.pause("unstuck");
      bot.modes.pause("elbow_room");
    } else {
      if (!doorCheckInterval) doorCheckInterval = startDoorInterval(bot);
      bot.modes.unpause("unstuck");
      bot.modes.unpause("elbow_room");
    }
  }
  clearInterval(doorCheckInterval);
  return true;
}

export async function moveAway(bot, distance) {
  /** Move away from the current position in any direction. */
  const pos = bot.entity.position;
  const goal = new pf.goals.GoalNear(pos.x, pos.y, pos.z, distance);
  const inverted_goal = new pf.goals.GoalInvert(goal);
  bot.pathfinder.setMovements(tuneMovements(bot, new Movements(bot)));

  if (bot.modes.isOn("cheat")) {
    const move = tuneMovements(bot, new Movements(bot));
    const path = await bot.pathfinder.getPathTo(move, inverted_goal, 10000);
    const last_move = path.path[path.path.length - 1];
    if (last_move) {
      bot.chat("/tp @s " + Math.floor(last_move.x) + " " + Math.floor(last_move.y) + " " + Math.floor(last_move.z));
      return true;
    }
  }

  await goToGoal(bot, inverted_goal);
  log(bot, `Moved away from ${pos.floored()} to ${bot.entity.position.floored()}.`);
  return true;
}

export async function moveAwayFromEntity(bot, entity, distance = 16) {
  /** Move away from the given entity. */
  const goal = new pf.goals.GoalFollow(entity, distance);
  const inverted_goal = new pf.goals.GoalInvert(goal);
  const retreatMovements = tuneMovements(bot, new Movements(bot));
  retreatMovements.canDig = false;
  bot.pathfinder.setMovements(retreatMovements);
  await bot.pathfinder.goto(inverted_goal);
  return true;
}

export async function avoidEnemies(bot, distance = 16) {
  /** Move a given distance away from all nearby enemy mobs. */
  bot.modes.pause("self_preservation");
  let enemy = world.getNearestEntityWhere(bot, (entity) => mc.isHostile(entity), distance);
  while (enemy) {
    const follow = new pf.goals.GoalFollow(enemy, distance + 1);
    const inverted_goal = new pf.goals.GoalInvert(follow);
    const retreatMovements = tuneMovements(bot, new Movements(bot));
    retreatMovements.canDig = false;
    bot.pathfinder.setMovements(retreatMovements);
    bot.pathfinder.setGoal(inverted_goal, true);
    await new Promise((resolve) => setTimeout(resolve, 500));
    enemy = world.getNearestEntityWhere(bot, (entity) => mc.isHostile(entity), distance);
    if (bot.interrupt_code) break;
    if (enemy && bot.entity.position.distanceTo(enemy.position) < 3) await attackEntity(bot, enemy, false);
  }
  bot.pathfinder.stop();
  log(bot, `Moved ${distance} away from enemies.`);
  return true;
}

export async function stay(bot, seconds = 30) {
  /** Stay in the current position until interrupted, with all reactive modes paused. */
  for (const mode of ["self_preservation", "unstuck", "cowardice", "self_defense", "hunting", "torch_placing", "item_collecting"]) {
    bot.modes.pause(mode);
  }
  const start = Date.now();
  while (!bot.interrupt_code && (seconds === -1 || Date.now() - start < seconds * 1000)) {
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  log(bot, `Stayed for ${(Date.now() - start) / 1000} seconds.`);
  return true;
}

export async function useDoor(bot, door_pos = null) {
  /** Open and walk through the door at the given position, or the nearest door if none given. */
  if (!door_pos) {
    for (const door_type of ["oak_door", "spruce_door", "birch_door", "jungle_door", "acacia_door", "dark_oak_door",
      "mangrove_door", "cherry_door", "bamboo_door", "crimson_door", "warped_door"]) {
      const found = world.getNearestBlock(bot, door_type, 16);
      if (found) {
        door_pos = found.position;
        break;
      }
    }
  } else {
    door_pos = Vec3(door_pos.x, door_pos.y, door_pos.z);
  }
  if (!door_pos) {
    log(bot, `Could not find a door to use.`);
    return false;
  }

  bot.pathfinder.setGoal(new pf.goals.GoalNear(door_pos.x, door_pos.y, door_pos.z, 1));
  await new Promise((resolve) => setTimeout(resolve, 1000));
  while (bot.pathfinder.isMoving()) {
    await new Promise((resolve) => setTimeout(resolve, 100));
  }

  const door_block = bot.blockAt(door_pos);
  await bot.lookAt(door_pos);
  if (!door_block._properties.open) await bot.activateBlock(door_block);

  bot.setControlState("forward", true);
  await new Promise((resolve) => setTimeout(resolve, 600));
  bot.setControlState("forward", false);
  await bot.activateBlock(door_block);

  log(bot, `Used door at ${door_pos}.`);
  return true;
}

export async function goToBed(bot) {
  /** Sleep in the nearest bed. */
  // Routed through world.getNearestBlocksWhere() (previously a direct bot-level search) so a
  // found bed is recorded in world memory too, the same as every other block search in this file.
  const beds = world.getNearestBlocksWhere(bot, (block) => block.name.includes("bed"), 32, 1);
  if (beds.length === 0) {
    log(bot, `Could not find a bed to sleep in.`);
    return false;
  }
  const bed = beds[0];
  await goToPosition(bot, bed.position.x, bed.position.y, bed.position.z);
  await bot.sleep(bed);
  log(bot, `You are in bed.`);
  bot.modes.pause("unstuck");
  while (bot.isSleeping) {
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  log(bot, `You have woken up.`);
  return true;
}

const BED_NEIGHBOUR_OFFSETS = [[1, 0], [-1, 0], [0, 1], [0, -1]];

export async function placeBed(bot, near = null) {
  /** Place a held bed in a clear, open spot near the given position (default: home, or here). */
  const bedItem = bot.inventory.items().find((item) => item.name.endsWith("_bed"));
  if (!bedItem) {
    log(bot, `Don't have a bed to place.`);
    return false;
  }
  const target = near ?? bot.spawnPoint ?? bot.entity.position;
  if (bot.entity.position.distanceTo(target) > 8) await goToPosition(bot, target.x, target.y, target.z, 4);

  // Real placement puts the bed's second half wherever the bot happened to be facing at the
  // moment it placed, not a fixed offset -- so success is verified by finding whichever cardinal
  // neighbour actually became a bed afterward, never assumed from the direction placed.
  const tried = new Set();
  for (const distance of [16, 24, 32, 40]) {
    // minDistance=2 keeps getNearestFreeSpace() from ever handing back a cell that fights her
    // own hitbox when placing -- see its own 1.3.0 header for why asking it to skip near
    // candidates, rather than taking the nearest and stepping away to retry, is the fix.
    const corner = world.getNearestFreeSpace(bot, 2, distance, 2);
    if (!corner) continue;
    const key = `${corner.x},${corner.y},${corner.z}`;
    if (tried.has(key)) continue;
    tried.add(key);
    // Re-checked fresh on every attempt, not cached: the server refuses a bed whose cell is
    // occupied (a mob standing on it, live-confirmed behavior), and who's standing where can
    // change between attempts.
    const occupied = world.getNearbyEntities(bot, 4).some((e) => e.position.distanceTo(corner.offset(0.5, 0, 0.5)) < 0.8);
    if (occupied) continue;

    const placed = await placeBlock(bot, bedItem.name, corner.x, corner.y, corner.z, "bottom", true);
    if (!placed) continue;
    await new Promise((resolve) => setTimeout(resolve, 400)); // the second half's update can land a tick later
    const otherHalf = BED_NEIGHBOUR_OFFSETS.map(([dx, dz]) => corner.offset(dx, 0, dz))
      .find((pos) => bot.blockAt(pos)?.name?.endsWith("_bed"));
    if (bot.blockAt(corner)?.name?.endsWith("_bed") && otherHalf) {
      log(bot, `Placed a ${bedItem.name} at ${corner}.`);
      return true;
    }
  }
  log(bot, `Could not find a clear, open spot to place a bed.`);
  return false;
}

export async function tillAndSow(bot, x, y, z, seedType = null) {
  /** Till the ground at the given position and plant the given seed type. */
  const pos = new Vec3(Math.floor(x), Math.floor(y), Math.floor(z));
  const block = bot.blockAt(pos);
  log(bot, `Planting ${seedType} at x:${x.toFixed(1)}, y:${y.toFixed(1)}, z:${z.toFixed(1)}.`);

  if (bot.modes.isOn("cheat")) {
    for (const remove of ["_seed", "_seeds"]) {
      if (seedType?.endsWith(remove)) seedType = seedType.replace(remove, "");
    }
    await placeBlock(bot, "farmland", x, y, z);
    await placeBlock(bot, seedType, x, y + 1, z);
    return true;
  }

  if (block.name !== "grass_block" && block.name !== "dirt" && block.name !== "farmland") {
    log(bot, `Cannot till ${block.name}, must be grass_block or dirt.`);
    return false;
  }
  const above = bot.blockAt(new Vec3(x, y + 1, z));
  if (above.name !== "air") {
    if (block.name === "farmland") {
      log(bot, `Land is already farmed with ${above.name}.`);
      return true;
    }
    const broken = await breakBlockAt(bot, x, y + 1, z);
    if (!broken) {
      log(bot, `Cannot cannot break above block to till.`);
      return false;
    }
  }
  if (bot.entity.position.distanceTo(block.position) > 4.5) {
    const pos2 = block.position;
    bot.pathfinder.setMovements(tuneMovements(bot, new Movements(bot)));
    await goToGoal(bot, new pf.goals.GoalNear(pos2.x, pos2.y, pos2.z, 4));
  }
  if (block.name !== "farmland") {
    const hoe = bot.inventory.items().find((item) => item.name.includes("hoe"));
    const to_equip = hoe?.name || "diamond_hoe";
    if (!(await equip(bot, to_equip))) {
      log(bot, `Cannot till, no hoes.`);
      return false;
    }
    await bot.activateBlock(block);
    log(bot, `Tilled block x:${x.toFixed(1)}, y:${y.toFixed(1)}, z:${z.toFixed(1)}.`);
  }
  if (seedType) {
    if (seedType.endsWith("seed") && !seedType.endsWith("seeds")) seedType += "s";
    const equipped_seeds = await equip(bot, seedType);
    if (!equipped_seeds) {
      log(bot, `No ${seedType} to plant.`);
      return false;
    }
    await bot.activateBlock(block);
    log(bot, `Planted ${seedType} at x:${x.toFixed(1)}, y:${y.toFixed(1)}, z:${z.toFixed(1)}.`);
  }
  return true;
}

// Real per-species ripe age and replant seed (minecraft-data mechanics, not assumed uniform --
// beetroot's own age range is 0-3, not wheat/carrots/potatoes' 0-7).
const CROP_MAX_AGE = { wheat: 7, carrots: 7, potatoes: 7, beetroots: 3 };
const CROP_REPLANT = { wheat: "wheat_seeds", carrots: "carrot", potatoes: "potato", beetroots: "beetroot_seeds" };

export async function harvestRipeCrops(bot, count = 8) {
  /** Harvest up to `count` ripe crops nearby, replanting from whatever's held or just dropped. */
  const cropNames = Object.keys(CROP_MAX_AGE);
  const ripe = world.getNearestBlocksWhere(bot, (block) => {
    if (!cropNames.includes(block.name)) return false;
    return Number(block.getProperties?.().age ?? -1) === CROP_MAX_AGE[block.name];
  }, 32, count);
  if (ripe.length === 0) {
    log(bot, `No ripe crops found nearby.`);
    return false;
  }
  let harvested = 0;
  for (const crop of ripe) {
    const { x, y, z } = crop.position;
    const broken = await breakBlockAt(bot, x, y, z);
    if (!broken) continue;
    harvested++;
    // Picked up BEFORE trying to replant -- a crop she didn't plant herself gives her no seed in
    // hand until this break's own drop lands, so replanting from only what she walked in with
    // would miss the common case.
    await pickupNearbyItems(bot);
    const seed = CROP_REPLANT[crop.name];
    if (seed) await tillAndSow(bot, x, y - 1, z, seed); // the farmland sits one cell below the crop
  }
  log(bot, `Harvested ${harvested} ripe crop(s).`);
  return harvested > 0;
}

export async function startFarmPlot(bot, seedType, width = 4, length = 4) {
  /** Till and plant a width x length plot of grass/dirt/farmland near the bot, or near water if found. */
  const candidates = [bot.entity.position.floored()];
  const water = world.getNearestBlocksWhere(bot, (block) => block.name === "water", 24, 1)[0];
  if (water) candidates.push(water.position.offset(1, 0, 1));

  for (const origin of candidates) {
    let planted = 0;
    for (let dx = 0; dx < width; dx++) {
      for (let dz = 0; dz < length; dz++) {
        const pos = origin.offset(dx, 0, dz);
        const ground = bot.blockAt(pos.offset(0, -1, 0));
        if (!ground || !["grass_block", "dirt", "farmland"].includes(ground.name)) continue;
        if (await tillAndSow(bot, pos.x, pos.y - 1, pos.z, seedType)) planted++;
      }
    }
    if (planted > 0) {
      log(bot, `Planted ${planted} ${seedType} in the plot.`);
      return planted;
    }
  }
  log(bot, `Could not plant ${seedType} anywhere in the plot -- no suitable ground found.`);
  return false;
}

export async function activateNearestBlock(bot, type) {
  /** Activate (right-click) the nearest block of the given type. */
  const block = world.getNearestBlock(bot, type, 16);
  if (!block) {
    log(bot, `Could not find any ${type} to activate.`);
    return false;
  }
  if (bot.entity.position.distanceTo(block.position) > 4.5) {
    const pos = block.position;
    bot.pathfinder.setMovements(tuneMovements(bot, new Movements(bot)));
    await goToGoal(bot, new pf.goals.GoalNear(pos.x, pos.y, pos.z, 4));
  }
  await bot.activateBlock(block);
  log(bot, `Activated ${type} at x:${block.position.x.toFixed(1)}, y:${block.position.y.toFixed(1)}, z:${block.position.z.toFixed(1)}.`);
  return true;
}

async function findAndGoToVillager(bot, id) {
  id = id + "";
  const entity = bot.entities[id];
  if (!entity) {
    log(bot, `Cannot find villager with id ${id}`);
    const entities = world.getNearbyEntities(bot, 16);
    let villager_list = "Available villagers:\n";
    for (const e of entities) {
      if (e.name === "villager") {
        if (e.metadata && e.metadata[16] === 1) villager_list += `${e.id}: baby villager\n`;
        else villager_list += `${e.id}: ${world.getVillagerProfession(e)}\n`;
      }
    }
    if (villager_list === "Available villagers:\n") {
      log(bot, "No villagers found nearby.");
      return null;
    }
    log(bot, villager_list);
    return null;
  }
  if (entity.entityType !== bot.registry.entitiesByName.villager.id) {
    log(bot, "Entity is not a villager");
    return null;
  }
  if (entity.metadata && entity.metadata[16] === 1) {
    log(bot, "This is either a baby villager or a villager with no job - neither can trade");
    return null;
  }
  const distance = bot.entity.position.distanceTo(entity.position);
  if (distance > 4) {
    log(bot, `Villager is ${distance.toFixed(1)} blocks away, moving closer...`);
    try {
      bot.modes.pause("unstuck");
      const goal = new pf.goals.GoalFollow(entity, 2);
      await goToGoal(bot, goal);
      log(bot, "Successfully reached villager");
    } catch (err) {
      log(bot, "Failed to reach villager - pathfinding error or villager moved");
      return null;
    } finally {
      bot.modes.unpause("unstuck");
    }
  }
  return entity;
}

export async function showVillagerTrades(bot, id) {
  /** Show available trades for a specified villager entity id. */
  const villagerEntity = await findAndGoToVillager(bot, id);
  if (!villagerEntity) return false;
  try {
    const villager = await bot.openVillager(villagerEntity);
    if (!villager.trades || villager.trades.length === 0) {
      log(bot, "This villager has no trades available - might be sleeping, a baby, or jobless");
      villager.close();
      return false;
    }
    log(bot, `Villager has ${villager.trades.length} available trades:`);
    stringifyTrades(bot, villager.trades).forEach((trade, i) => log(bot, `${i + 1}: ${trade}`));
    villager.close();
    return true;
  } catch (err) {
    log(bot, "Failed to open villager trading interface - they might be sleeping, a baby, or jobless");
    return false;
  }
}

export async function tradeWithVillager(bot, id, index, count) {
  /** Trade with a specified villager: 1-based trade index, repeated `count` times. */
  const villagerEntity = await findAndGoToVillager(bot, id);
  if (!villagerEntity) return false;
  try {
    const villager = await bot.openVillager(villagerEntity);
    if (!villager.trades || villager.trades.length === 0) {
      log(bot, "This villager has no trades available - might be sleeping, a baby, or jobless");
      villager.close();
      return false;
    }
    const tradeIndex = parseInt(index) - 1;
    const trade = villager.trades[tradeIndex];
    if (!trade) {
      log(bot, `Trade ${index} not found. This villager has ${villager.trades.length} trades available.`);
      villager.close();
      return false;
    }
    if (trade.disabled) {
      log(bot, `Trade ${index} is currently disabled`);
      villager.close();
      return false;
    }
    const item_2 = trade.inputItem2 ? stringifyItem(bot, trade.inputItem2) + " " : "";
    log(bot, `Trading ${stringifyItem(bot, trade.inputItem1)} ${item_2}for ${stringifyItem(bot, trade.outputItem)}...`);
    const maxPossibleTrades = trade.maximumNbTradeUses - trade.nbTradeUses;
    const actualCount = Math.min(count, maxPossibleTrades);
    if (actualCount <= 0) {
      log(bot, `Trade ${index} has been used to its maximum limit`);
      villager.close();
      return false;
    }
    if (!hasResources(villager.slots, trade, actualCount)) {
      log(bot, `Don't have enough resources to execute trade ${index} ${actualCount} time(s)`);
      villager.close();
      return false;
    }
    try {
      await bot.trade(villager, tradeIndex, actualCount);
      log(bot, `Successfully traded ${actualCount} time(s)`);
      villager.close();
      return true;
    } catch (tradeErr) {
      log(bot, "An error occurred while trying to execute the trade");
      villager.close();
      return false;
    }
  } catch (err) {
    log(bot, "Failed to open villager trading interface");
    return false;
  }
}

function hasResources(window, trade, count) {
  const enough = (item) => {
    let c = 0;
    window.forEach((element) => {
      if (element && element.type === item.type && element.metadata === item.metadata) c += element.count;
    });
    return c >= item.count * count;
  };
  return enough(trade.inputItem1) && (!trade.inputItem2 || enough(trade.inputItem2));
}

function stringifyTrades(bot, trades) {
  return trades.map((trade) => {
    let text = stringifyItem(bot, trade.inputItem1);
    if (trade.inputItem2) text += ` & ${stringifyItem(bot, trade.inputItem2)}`;
    text += trade.disabled ? " x " : " » ";
    text += stringifyItem(bot, trade.outputItem);
    return `(${trade.nbTradeUses}/${trade.maximumNbTradeUses}) ${text}`;
  });
}

function stringifyItem(bot, item) {
  if (!item) return "nothing";
  let text = `${item.count} ${item.displayName}`;
  if (item.nbt && item.nbt.value) {
    const { ench, StoredEnchantments, Potion, display } = item.nbt.value;
    if (Potion) text += ` of ${Potion.value.replace(/_/g, " ").split(":")[1] || "unknown type"}`;
    if (display) text += ` named ${display.value.Name.value}`;
    if (ench || StoredEnchantments) {
      text += ` enchanted with ${(ench || StoredEnchantments).value.value.map((e) => {
        return bot.registry.enchantments[e.id.value].displayName + " " + e.lvl.value;
      }).join(" ")}`;
    }
  }
  return text;
}

export async function digDown(bot, distance = 10) {
  /** Dig straight down, stopping at lava, water, or a fall of >=3 blocks below. */
  const start_block_pos = bot.blockAt(bot.entity.position).position;
  for (let i = 1; i <= distance; i++) {
    const targetBlock = bot.blockAt(start_block_pos.offset(0, -i, 0));
    let belowBlock = bot.blockAt(start_block_pos.offset(0, -i - 1, 0));
    if (!targetBlock || !belowBlock) {
      log(bot, `Dug down ${i - 1} blocks, but reached the end of the world.`);
      return true;
    }
    if (targetBlock.name === "lava" || targetBlock.name === "water" || belowBlock.name === "lava" || belowBlock.name === "water") {
      log(bot, `Dug down ${i - 1} blocks, but reached ${belowBlock ? belowBlock.name : "(lava/water)"}`);
      return false;
    }
    const MAX_FALL_BLOCKS = 2;
    let num_fall_blocks = 0;
    for (let j = 0; j <= MAX_FALL_BLOCKS; j++) {
      if (!belowBlock || (belowBlock.name !== "air" && belowBlock.name !== "cave_air")) break;
      num_fall_blocks++;
      belowBlock = bot.blockAt(belowBlock.position.offset(0, -1, 0));
    }
    if (num_fall_blocks > MAX_FALL_BLOCKS) {
      log(bot, `Dug down ${i - 1} blocks, but reached a drop below the next block.`);
      return false;
    }
    if (targetBlock.name === "air" || targetBlock.name === "cave_air") continue;
    const dug = await breakBlockAt(bot, targetBlock.position.x, targetBlock.position.y, targetBlock.position.z);
    if (!dug) {
      log(bot, "Failed to dig block at position:" + targetBlock.position);
      return false;
    }
  }
  log(bot, `Dug down ${distance} blocks.`);
  return true;
}

export async function goToSurface(bot) {
  /** Navigate to the surface (highest non-air block at the bot's current x,z). */
  const pos = bot.entity.position;
  for (let y = 360; y > -64; y--) {
    const block = bot.blockAt(new Vec3(pos.x, y, pos.z));
    if (!block || block.name === "air" || block.name === "cave_air") continue;
    const surfaceY = block.position.y + 1;
    // 1.4.0: the bot standing on the topmost block of its own column is exactly this loop's own
    // target -- goToPosition would then report a trivial "You have reached..." without the bot
    // moving at all, identical in text to a real arrival after real travel. Confirmed live: both
    // bots sat frozen in place for 150-245 decision ticks straight, repeatedly calling this with
    // zero inventory change, because every single call "succeeded". Reporting this case on its
    // own, distinctly, as a failure gives the decision loop an actual signal to act on.
    if (Math.abs(pos.y - surfaceY) < 1) {
      log(bot, `Already at the surface (y=${Math.round(pos.y)}) -- nothing to do.`);
      return false;
    }
    await goToPosition(bot, block.position.x, surfaceY, block.position.z, 0);
    log(bot, `Going to the surface at y=${surfaceY}.`);
    return true;
  }
  return false;
}

export async function useToolOn(bot, toolName, targetName) {
  /** Equip a tool and use it on the nearest matching target (entity type, block type, or "nothing"). */
  if (!bot.inventory.slots.find((slot) => slot && slot.name === toolName) && bot.game.gameMode !== "creative") {
    log(bot, `You do not have any ${toolName} to use.`);
    return false;
  }

  targetName = targetName.toLowerCase();
  if (targetName === "nothing") {
    const equipped = await equip(bot, toolName);
    if (!equipped) return false;
    await bot.activateItem();
    log(bot, `Used ${toolName}.`);
  } else if (world.isEntityType(bot, targetName)) {
    const entity = world.getNearestEntityWhere(bot, (e) => e.name === targetName, 64);
    if (!entity) {
      log(bot, `Could not find any ${targetName}.`);
      return false;
    }
    await goToPosition(bot, entity.position.x, entity.position.y, entity.position.z);
    if (toolName === "hand") await bot.unequip("hand");
    else {
      const equipped = await equip(bot, toolName);
      if (!equipped) return false;
    }
    await bot.useOn(entity);
    log(bot, `Used ${toolName} on ${targetName}.`);
  } else {
    let block = null;
    if (targetName === "water" || targetName === "lava") {
      const blocks = world.getNearestBlocksWhere(bot, (b) => b.name === targetName && b.metadata === 0, 64, 1);
      if (blocks.length === 0) {
        log(bot, `Could not find any source ${targetName}.`);
        return false;
      }
      block = blocks[0];
    } else {
      block = world.getNearestBlock(bot, targetName, 64);
    }
    if (!block) {
      log(bot, `Could not find any ${targetName}.`);
      return false;
    }
    return await useToolOnBlock(bot, toolName, block);
  }
  return true;
}

export async function useToolOnBlock(bot, toolName, block) {
  /** Use a tool on a specific block reference. */
  const distance = toolName === "water_bucket" && block.name !== "lava" ? 1.5 : 2;
  await goToPosition(bot, block.position.x, block.position.y, block.position.z, distance);
  await bot.lookAt(block.position.offset(0.5, 0.5, 0.5));

  const viewBlocked = () => {
    const blockInView = bot.blockAtCursor(5);
    const headPos = bot.entity.position.offset(0, bot.entity.height, 0);
    return blockInView && !blockInView.position.equals(block.position) &&
      blockInView.position.distanceTo(headPos) < block.position.distanceTo(headPos);
  };
  if (viewBlocked()) {
    const blockedBy = bot.blockAtCursor(5);
    log(bot, `Block ${blockedBy.name} is in the way, moving closer...`);
    const nearbyPos = block.position.offset(Math.random() * 2 - 1, 0, Math.random() * 2 - 1);
    await goToPosition(bot, nearbyPos.x, nearbyPos.y, nearbyPos.z, 1);
    await bot.lookAt(block.position.offset(0.5, 0.5, 0.5));
    if (viewBlocked()) {
      const stillBlocked = bot.blockAtCursor(5);
      log(bot, `Block ${stillBlocked.name} is in the way, not using ${toolName}.`);
      return false;
    }
  }

  const equipped = await equip(bot, toolName);
  if (!equipped) {
    log(bot, `Could not equip ${toolName}.`);
    return false;
  }
  if (toolName.includes("bucket")) await bot.activateItem();
  else await bot.activateBlock(block);
  log(bot, `Used ${toolName} on ${block.name}.`);
  return true;
}
