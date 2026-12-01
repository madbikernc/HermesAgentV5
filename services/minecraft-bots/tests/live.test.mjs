// Version: 2.1.0
//
// 2.1.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 46): new scenario for skills.js 1.12.0's
// craftRecipe() sub-ingredient auto-chaining -- crafts a stick from a log alone, with no planks on
// hand, confirming the chain-craft-then-retry path actually works live, not just in source-scan
// unit tests. Confirmed 2/2 clean passes after this phase's own settle-delay fix for a live race
// found testing it (a chain-crafted ingredient's own bot.craft() can still be settling server-side
// the instant it resolves).
//
// 2.0.1 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 43, found while investigating this
// session's own pathfinder-timeout report): the bot setup here installed a raw, untuned
// `new Movements(bot)` with canDig hardcoded off, instead of pathfinding.js's own
// setupPathfinding() -- the real function index.js wires up on every production bot. That meant
// this test bot had none of production's stuck-loop safety nets (STUCK_BURST_THRESHOLD/
// DIG_ERROR_BURST_THRESHOLD, which force-abandon a goal stuck in a success->stuck->success loop)
// or its path_update/path_reset diagnostic logging, so a scenario that hit that exact pathology
// hung silently until the external 900s `timeout` killed it, instead of self-aborting in seconds
// the way production does. Switched to calling setupPathfinding(bot, {username: TESTER})
// directly, which also installs installDoorSupport()/installSteppedGoto() itself -- the separate
// calls to those (and the now-unused raw Movements/installDoorSupport/installSteppedGoto
// imports) are removed, since calling them twice would double-register their listeners.
// setupPathfinding() itself leaves canDig at the library default (true, right for production);
// this harness's own deliberate canDig=false baseline is restored with one explicit line right
// after, so every scenario that relies on inheriting it (not just the ones that set it directly)
// keeps the exact behavior it had before.
//
// 2.0.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phases 34-41): full rewrite. This file had been
// silently non-functional since the architecture restart -- its shared imports included actions.js
// and tunneling.js, both archived, so the whole file failed at import time (one dead ES import
// kills every scenario, not just the ones using it), never flagged until now.
//
// Research found the picture better than "entirely broken": only actions.js and tunneling.js are
// actually archived. arbiter.js (preemption), equipment.js (armor), swim-movements.js (doors/
// water), and shelter.js (hole/room detection) are all still live, unmodified -- the dead
// performAction(bot, {type, ...}, TESTER) dispatch is replaced here with commands.js's own live
// entry point, performCommand(bot, "!name", args, opts), confirmed to request arbiter.js control
// then run the matching skills.js function -- same guarantees, different front door.
//
// Four real, previously-undiscovered gaps, all closed this same pass (not ported, built fresh,
// calling into the live primitives above -- see shelter-skills.js/ranching-skills.js/skills.js's
// own 1.9.0/1.8.0 headers for the lessons-learned research behind each): shelter building/repair,
// pens/ranching, farming harvest/replant, and bed placement.
//
// A real bug found porting the combat scenario: skills.js's attackEntity() logged "Successfully
// killed" for a mob that merely fled past the attack radius, indistinguishable from a real kill --
// fixed in skills.js 1.7.1. A second real gap found porting the "won't block a chest lid" scenario:
// placeBlock() never consulted shelter.js's own wouldBlockAccess() at all -- fixed in skills.js
// 1.7.2. A third found relying on getNearestFreeSpace() for this phase's own new site searches: its
// "top is air" check was a no-op due to real operator precedence -- fixed in world.js 1.2.0.
//
// A real architecture gap found while designing this rewrite, flagged here rather than fixed (out
// of scope for a test-harness rewrite): world-memory.js's own MEMORY_AGENT was hardcoded, with no
// isolation knob for a live test run against the real server -- unlike the old architecture's
// MC_MEMORY_ROOT (a local file, trivially isolated), this store is the real fleet's shared, remote
// hermes-memory instance. Fixed in world-memory.js 2.4.0 (MC_MEMORY_AGENT override); this file sets
// it before any bot module loads, same discipline as the old MC_MEMORY_ROOT isolation below.
//
// A real capability gap found reading craftRecipe() directly, NOT present in the old architecture:
// it crafts exactly one recipe in one call (bot.craft(recipe, num, table)) with no sub-ingredient
// chaining -- a recipe needing sticks when only planks are held simply fails, "don't have the
// ingredients", rather than auto-crafting the sticks first the way the old actions.js's craftItem()
// did. This is a real regression versus the old architecture, found here, NOT fixed here (a
// correctness fix to craftRecipe() itself is out of scope for a test-harness rewrite) -- flagged in
// MINECRAFT_BOTS_RESTART_PLAN.md for a future pass. Every crafting scenario below was written
// around this real constraint (single-level recipes only), not against the old chaining behavior.
//
// Explicitly retired, not ported (documented gap, not silently dropped -- see the restart plan's
// own Phase 41 entry for the full reasoning): get_wool (shear/hunt/string fallbacks for wool --
// never part of this phase's named scope), the two "Builder checklist... marked unusable"
// isUtilityUsable scenarios (superseded by diagnoseStall, Phase 30, which now tells the model
// concretely why a command failed on every attempt instead of silently counting failures), the two
// "hunt" scenarios (no hunt capability exists, only a hunting REFLEX mode, not model-callable),
// MB-16 explore/village scouting (no explore capability exists), "gather_seeds" (breaking grass for
// seeds -- a different mechanic than this phase's till/sow/harvest, not built), MB-08 place_home
// (dropped with bed/shelter placement, which now use their own site-search instead), and the old
// architecture's communal-shelter/reface_shelter/crowded-core-widening/wrong-way-door-reset/
// doorless-shell-finished-later scenarios (this phase's shelter-skills.js is a deliberately smaller,
// individual-shelter-only design -- see its own header).
//
// Run on a Spark node (needs node_modules and the vault/SSH access rcon.py uses):
//   node tests/live.test.mjs                 run every scenario
//   node tests/live.test.mjs combat armor    run only scenarios whose name contains a filter
//
// Chest/pen/bed sightings go to a test-only MC_MEMORY_AGENT namespace, never the real fleet's.
// Every behavior fix that is observable in-world should add a scenario here (see tests/README.md).
//
// Revision History: see git history before 2.0.0 for every scenario this rewrite is a successor
// to -- this file's own prior per-scenario changelog (1.0.0 through 1.43.1) is superseded, not
// deleted from the project's history.
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { fileURLToPath } from "node:url";
import mineflayer from "mineflayer";
import pathfinderPkg from "mineflayer-pathfinder";
import collectBlockPkg from "mineflayer-collectblock";
import pvpPkg from "mineflayer-pvp";
import { Vec3 } from "vec3";

// Isolation BEFORE the bot modules load: world-memory.js's own MEMORY_AGENT is read at import
// time (world-memory.js 2.4.0's own header has the full story -- this store is the real fleet's
// shared, remote hermes-memory instance, with no isolation otherwise).
process.env.MC_MEMORY_AGENT ||= "minecraft-world-memory-test";

const { performCommand } = await import("../commands.js");
const arbiter = await import("../arbiter.js");
const { equipBestArmor, installEnchantsFix } = await import("../equipment.js");
const { SwimMovements, isPenFence } = await import("../swim-movements.js");
const { setupPathfinding } = await import("../pathfinding.js");
const { isProtectedBlockName } = await import("../action-vocab.js");
const { MODES, runModes } = await import("../modes.js");
const skills = await import("../skills.js");
const world = await import("../world.js");
const worldMemory = await import("../world-memory.js");

const { pathfinder, goals } = pathfinderPkg;
const execFileAsync = promisify(execFile);

const HOST = process.env.MC_HOST || "192.168.1.221";
const PORT = parseInt(process.env.MC_PORT || "25580", 10);
const TESTER = process.env.MC_TEST_USERNAME || "MBTester";
// Arena: far from the fleet's home so real bots never wander in; y=200 so nothing spawns around it.
const ARENA = { x: 2000, y: 200, z: 2000, r: 10 };
const TAG = "mbtest";
const RCON = fileURLToPath(new URL("./live/rcon.py", import.meta.url));
const filters = process.argv.slice(2);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function rcon(...commands) {
  const { stdout } = await execFileAsync("python3", [RCON, ...commands], { timeout: 90_000 });
  return stdout;
}

async function waitFor(predicate, ms, what) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    const v = predicate();
    if (v) return v;
    await sleep(100);
  }
  throw new Error(`timed out after ${ms}ms waiting for ${what}`);
}

const { x, y, z, r } = ARENA;
async function buildArena() {
  await rcon(
    `forceload add ${x - r} ${z - r} ${x + r} ${z + r}`,
    `fill ${x - r} ${y} ${z - r} ${x + r} ${y} ${z + r} minecraft:sea_lantern`,
    `fill ${x - r} ${y + 1} ${z - r} ${x + r} ${y + 4} ${z + r} minecraft:air`,
    `fill ${x - r} ${y + 1} ${z - r} ${x + r} ${y + 3} ${z - r} minecraft:glass`,
    `fill ${x - r} ${y + 1} ${z + r} ${x + r} ${y + 3} ${z + r} minecraft:glass`,
    `fill ${x - r} ${y + 1} ${z - r} ${x - r} ${y + 3} ${z + r} minecraft:glass`,
    `fill ${x + r} ${y + 1} ${z - r} ${x + r} ${y + 3} ${z + r} minecraft:glass`,
  );
}

async function resetTester() {
  await rcon(
    `kill @e[tag=${TAG}]`,
    `fill ${x - r + 1} ${y + 1} ${z - r + 1} ${x + r - 1} ${y + 4} ${z + r - 1} minecraft:air`,
    `kill @e[type=minecraft:item,x=${x - r},y=${y},z=${z - r},dx=${2 * r},dy=6,dz=${2 * r}]`,
    `gamemode survival ${TESTER}`,
    `clear ${TESTER}`,
    `effect clear ${TESTER}`,
    `effect give ${TESTER} minecraft:resistance 600 4 true`,
    `effect give ${TESTER} minecraft:saturation 1 20 true`,
    `tp ${TESTER} ${x} ${y + 1} ${z}`,
  );
  await waitFor(() => bot.entity && bot.entity.position.distanceTo({ x, y: y + 1, z }) < 3, 15_000, "tester at arena");
  arbiter.cancelAndClear(bot);
  bot.spawnPoint = null;
  bot.output = "";
}

// `tanky`: 1000 health, so it can't die before a slow (~8s) RCON step lands.
async function summonHusk(dx, { tanky = false } = {}) {
  const hp = tanky ? ',Health:1000f,attributes:[{id:"minecraft:max_health",base:1000}]' : "";
  await rcon(`summon minecraft:husk ${x + dx} ${y + 1} ${z} {PersistenceRequired:1b,Tags:["${TAG}"]${hp}}`);
  return waitFor(() => Object.values(bot.entities).find((e) => e.name === "husk" &&
    e.position.distanceTo(bot.entity.position) < 12), 10_000, "husk to appear");
}

// Every real command call goes through this, matching index.js's own decisionTick convention
// (commands.js 1.1.0's own header): bot.output is reset immediately before each call, so whatever
// lands there is that command's own real result text, not a previous call's leftovers.
async function runCommand(name, args = [], opts = {}) {
  bot.output = "";
  return performCommand(bot, name, args, opts);
}

// Bounded variant for commands whose own internal pathfinding/collectBlock search can hang with
// no external cap of its own (found live, Phase 43: a stuck-loop deadlock with nothing watching
// it just hangs silently in this harness, where index.js's own setupPathfinding() would otherwise
// have broken it within seconds -- see withTimeoutMs above). setGoal(null) is a best-effort
// rescue attempt even without a direct handle to whatever Movements instance is in play.
async function runCommandBounded(name, args = [], ms = 30_000) {
  return withTimeoutMs(runCommand(name, args), ms, () => bot.pathfinder.setGoal(null));
}

// ---- scenarios -----------------------------------------------------------------------------
const scenarios = [];
const scenarioCleanup = []; // undo steps a scenario registers; run after it, pass or fail
const scenario = (name, fn) => scenarios.push({ name, fn });

// ---- combat (skills.js 1.7.1's death-vs-fled fix) ------------------------------------------

scenario("Combat: attack actually fights and kills a real mob", async () => {
  await rcon(`give ${TESTER} minecraft:iron_sword`);
  await waitFor(() => bot.inventory.items().some((i) => i.name === "iron_sword"), 5000, "sword");
  const husk = await summonHusk(4);
  const result = await runCommand("!attack", ["husk"]);
  assert.match(result, /successfully killed/i, result);
  await waitFor(() => !bot.entities[husk.id], 5000, "dead husk to be removed");
});

scenario("Combat: a target that flees out of range is 'lost track', not a false kill", async () => {
  await rcon(`give ${TESTER} minecraft:wooden_sword`);
  const husk = await summonHusk(6, { tanky: true });
  const pending = runCommand("!attack", ["husk"]);
  await sleep(2000);
  await rcon(`tp @e[tag=${TAG}] ${x} ${y + 1} ${z + 600}`);
  const result = await pending;
  assert.match(result, /lost track/i, result);
  assert.doesNotMatch(result, /successfully killed/i);
});

// ---- preemption (arbiter.js, unchanged) ----------------------------------------------------

scenario("Preemption: a higher tier revokes a lower tier's control, and a stale request is refused", async () => {
  const routine = await arbiter.requestControl(bot, arbiter.OWNERS.ROUTINE);
  assert(routine, "got routine control");
  const emergency = await arbiter.requestControl(bot, arbiter.OWNERS.HEALTH_CRITICAL);
  assert(emergency, "got emergency control");
  try {
    assert.equal(routine.token.preempted, true, "the lower tier was preempted");
    const stale = await arbiter.requestControl(bot, arbiter.OWNERS.ROUTINE, { waitMs: 0 });
    assert(!stale, "a routine request cannot unseat the still-held emergency control");
  } finally {
    emergency.release();
  }
});

scenario("Preemption: a takeover closes the interrupted action's open window", async () => {
  await rcon(`setblock ${x + 2} ${y + 1} ${z} minecraft:crafting_table`);
  const table = await waitFor(() => { const b = bot.blockAt(new Vec3(x + 2, y + 1, z)); return b?.name === "crafting_table" && b; },
    5000, "crafting table");
  const routine = await arbiter.requestControl(bot, arbiter.OWNERS.ROUTINE);
  await bot.openBlock(table);
  await waitFor(() => bot.currentWindow, 5000, "window open");
  const emergency = await arbiter.requestControl(bot, arbiter.OWNERS.HEALTH_CRITICAL);
  try {
    await waitFor(() => !bot.currentWindow, 3000, "window closed by the takeover");
    assert.equal(routine.token.preempted, true);
  } finally {
    emergency.release();
  }
});

// ---- armor (equipment.js, unchanged) -------------------------------------------------------

scenario("Armor: better worn armor is kept, and a better carried piece is equipped", async () => {
  await rcon(`item replace entity ${TESTER} armor.head with minecraft:netherite_helmet`,
    `give ${TESTER} minecraft:leather_helmet`);
  const head = () => bot.inventory.slots[bot.getEquipmentDestSlot("head")]?.name;
  await waitFor(() => head() === "netherite_helmet" && bot.inventory.items().some((i) => i.name === "leather_helmet"),
    5000, "helmets in place");
  for (let i = 0; i < 3; i++) {
    await equipBestArmor(bot);
    await sleep(300);
    assert.equal(head(), "netherite_helmet", `refresh ${i + 1} kept the netherite helmet`);
  }
  await rcon(`clear ${TESTER} minecraft:leather_helmet`,
    `item replace entity ${TESTER} armor.head with minecraft:leather_helmet`, `give ${TESTER} minecraft:iron_helmet`);
  await waitFor(() => head() === "leather_helmet" && bot.inventory.items().some((i) => i.name === "iron_helmet"),
    5000, "leather worn, iron carried");
  await equipBestArmor(bot);
  await waitFor(() => head() === "iron_helmet", 5000, "iron helmet equipped");
});

// ---- food -----------------------------------------------------------------------------------

const held = (name) => bot.inventory.items().filter((i) => i.name === name).reduce((n, i) => n + i.count, 0);

scenario("Food: a hungry bot eats what she's given", async () => {
  await rcon(`effect give ${TESTER} minecraft:hunger 10 255 true`);
  await waitFor(() => bot.food <= 16, 30_000, "food to drop");
  await rcon(`effect clear ${TESTER} minecraft:hunger`, `give ${TESTER} minecraft:cod 4`);
  await waitFor(() => held("cod") >= 4, 5000, "cod");
  const before = bot.food;
  const result = await runCommand("!consume", ["cod"]);
  assert.match(result, /cod/i, result);
  await waitFor(() => bot.food > before, 5000, "food to go up");
});

async function placeChest(dx, dz, items) {
  const nbt = items.map(([id, count], slot) => `{Slot:${slot}b,id:"minecraft:${id}",count:${count}}`).join(",");
  await rcon(`setblock ${x + dx} ${y + 1} ${z + dz} minecraft:chest{Items:[${nbt}]}`);
  await waitFor(() => bot.blockAt(new Vec3(x + dx, y + 1, z + dz))?.name === "chest", 5000, "chest placed");
}

scenario("Food: takes food out of a chest", async () => {
  await placeChest(3, 0, [["bread", 5]]);
  const result = await runCommand("!takeFromChest", ["bread", 5]);
  assert.doesNotMatch(result, /error/i, result);
  await waitFor(() => held("bread") > 0, 5000, "bread in inventory");
});

// ---- crafting (single-level recipes only -- see this file's own 2.0.0 header) --------------

scenario("Crafting: planks from a single log", async () => {
  await rcon(`give ${TESTER} minecraft:oak_log 1`);
  await waitFor(() => held("oak_log") >= 1, 5000, "a log");
  const result = await runCommand("!craftRecipe", ["oak_planks", 1]);
  assert.match(result, /successfully crafted/i, result);
  await waitFor(() => held("oak_planks") >= 4, 5000, "planks from the log");
});

scenario("Crafting: sticks auto-chained from logs alone, with no planks on hand", async () => {
  await rcon(`give ${TESTER} minecraft:oak_log 1`);
  await waitFor(() => held("oak_log") >= 1 && held("oak_planks") === 0 && held("stick") === 0, 5000, "only a log, no planks or sticks");
  const result = await runCommand("!craftRecipe", ["stick", 1]);
  assert.match(result, /successfully crafted/i, result);
  await waitFor(() => held("stick") >= 4, 5000, "sticks chained from the log alone");
});

scenario("Crafting: a table-requiring item is crafted using a real table already standing nearby", async () => {
  await rcon(`setblock ${x + 2} ${y + 1} ${z} minecraft:crafting_table`,
    `give ${TESTER} minecraft:oak_planks 8`);
  await waitFor(() => held("oak_planks") >= 8 &&
    bot.blockAt(new Vec3(x + 2, y + 1, z))?.name === "crafting_table", 5000, "planks and a standing table");
  const result = await runCommand("!craftRecipe", ["chest", 1]);
  assert.match(result, /successfully crafted/i, result);
  await waitFor(() => held("chest") >= 1, 5000, "a chest");
  const tableId = bot.registry.blocksByName.crafting_table.id;
  const tables = bot.findBlocks({ matching: tableId, point: new Vec3(x, y + 1, z), maxDistance: 16, count: 5 });
  assert.equal(tables.length, 1, "used the table that was already standing there, not a second one");
});

scenario("Beds: crafts a coloured bed directly from wool and planks", async () => {
  await rcon(`setblock ${x + 2} ${y + 1} ${z} minecraft:crafting_table`,
    `give ${TESTER} minecraft:red_wool 3`, `give ${TESTER} minecraft:oak_planks 3`);
  await waitFor(() => held("red_wool") >= 3 && held("oak_planks") >= 3 &&
    bot.blockAt(new Vec3(x + 2, y + 1, z))?.name === "crafting_table", 8000, "wool, planks, and a table");
  const result = await runCommand("!craftRecipe", ["red_bed", 1]);
  assert.match(result, /successfully crafted/i, result);
  await waitFor(() => held("red_bed") >= 1, 5000, "a red bed");
});

scenario("Crafting: torches from coal and sticks", async () => {
  await rcon(`give ${TESTER} minecraft:coal 2`, `give ${TESTER} minecraft:stick 2`);
  await waitFor(() => held("coal") >= 2 && held("stick") >= 2, 8000, "coal and sticks");
  const result = await runCommand("!craftRecipe", ["torch", 2]);
  assert.match(result, /successfully crafted/i, result);
  await waitFor(() => held("torch") >= 4, 10_000, "torches from two recipe runs");
});

// ---- doors/water (swim-movements.js, unchanged; isProtectedBlockName now from action-vocab.js) --

async function doorRoom(block, { gapAbove = false } = {}) {
  const wall = [];
  for (const [x1, z1, x2, z2] of [[-2, -2, 2, -2], [-2, 2, 2, 2], [-2, -2, -2, 2], [2, -2, 2, 2]]) {
    wall.push(`fill ${x + x1} ${y + 1} ${z + z1} ${x + x2} ${y + 3} ${z + z2} minecraft:glass`);
  }
  await rcon(...wall, `fill ${x - 2} ${y + 4} ${z - 2} ${x + 2} ${y + 4} ${z + 2} minecraft:glass`);
  const door = block.endsWith("_door");
  const lower = door ? `${block}[facing=south,half=lower,hinge=left,${"OPEN"}]` : `${block}[facing=south,${"OPEN"}]`;
  return {
    door,
    async place(open) {
      const state = (b) => b.replace("OPEN", `open=${open}`);
      const cmds = [`setblock ${x} ${y + 1} ${z + 2} minecraft:${state(lower)}`];
      if (door) cmds.push(`setblock ${x} ${y + 2} ${z + 2} minecraft:${state(`${block}[facing=south,half=upper,hinge=left,OPEN]`)}`);
      else if (gapAbove) cmds.push(`setblock ${x} ${y + 2} ${z + 2} minecraft:air`);
      await rcon(...cmds);
      await waitFor(() => bot.blockAt(new Vec3(x, y + 1, z + 2))?.name === block &&
        bot.blockAt(new Vec3(x, y + 1, z + 2)).getProperties().open === open, 5000, `${block} open=${open}`);
    },
  };
}
// canDig is deliberately left untouched here (SwimMovements' own default) -- callers that need
// digging off (the door scenarios, proving she goes through the door rather than the wall) set it
// explicitly; a scenario that needs real digging (sealed-in-rock) must not have this silently
// turned off for it, a real bug this file's own first live run found (she never moved at all).
function movementsRespectingProtectedBlocks() {
  const movements = new SwimMovements(bot);
  movements.canOpenDoors = true;
  for (const block of bot.registry.blocksArray) {
    if (isProtectedBlockName(block.name)) movements.blocksCantBreak.add(block.id);
  }
  return movements;
}
function useBotMovements() {
  rcon(`give ${TESTER} minecraft:cobblestone 16`).catch(() => {});
  const movements = movementsRespectingProtectedBlocks();
  movements.canDig = false;
  const previous = bot.pathfinder.movements;
  bot.pathfinder.setMovements(movements);
  scenarioCleanup.push(() => bot.pathfinder.setMovements(previous));
}
async function walkTo(tx, tz) {
  await withTimeoutMs(bot.pathfinder.goto(new goals.GoalBlock(tx, y + 1, tz)), 30_000, () => bot.pathfinder.setGoal(null));
  assert(bot.entity.position.distanceTo(new Vec3(tx + 0.5, y + 1, tz + 0.5)) < 1.5, `ended at ${bot.entity.position}`);
}
function withTimeoutMs(promise, ms, onTimeout) {
  let timer;
  return Promise.race([promise, new Promise((_, reject) => {
    timer = setTimeout(() => { onTimeout(); reject(new Error(`no route after ${ms}ms`)); }, ms);
  })]).finally(() => clearTimeout(timer));
}
for (const [label, block, open, gapAbove] of [
  ["a closed door", "oak_door", false], ["an open door", "oak_door", true],
  ["an open fence gate", "oak_fence_gate", true, true], ["a closed fence gate", "oak_fence_gate", false, true],
]) {
  scenario(`Doors: walks out of a room through ${label}`, async () => {
    useBotMovements();
    const room = await doorRoom(block, { gapAbove });
    await room.place(open);
    await walkTo(x, z + 5);
    assert.equal(bot.blockAt(new Vec3(x, y + 1, z + 2))?.name, block, "the door/gate is still there (not dug)");
    await waitFor(() => bot.blockAt(new Vec3(x, y + 1, z + 2)).getProperties().open === false, 5000, "it shut behind her");
  });
}

scenario("Pathfinding: a water channel past the search budget is crossed leg by leg", async () => {
  const movements = bot.pathfinder.movements;
  const { liquidCost } = movements;
  const { searchRadius } = bot.pathfinder;
  movements.liquidCost = 20;
  bot.pathfinder.searchRadius = 48;
  scenarioCleanup.push(() => { movements.liquidCost = liquidCost; bot.pathfinder.searchRadius = searchRadius; });
  await rcon(`fill ${x + 2} ${y + 1} ${z - r + 1} ${x + 5} ${y + 1} ${z + r - 1} minecraft:water`);
  await waitFor(() => bot.blockAt(new Vec3(x + 3, y + 1, z))?.name === "water", 5000, "the channel");
  await withTimeoutMs(bot.pathfinder.goto(new goals.GoalNear(x + 8, y + 1, z, 1)), 60_000, () => bot.pathfinder.setGoal(null));
  assert(bot.entity.position.x > x + 6, `she got across: ${bot.entity.position}`);
});

scenario("Doors: walks into a room through an open door", async () => {
  useBotMovements();
  const room = await doorRoom("spruce_door");
  await rcon(`tp ${TESTER} ${x} ${y + 1} ${z + 5}`);
  await waitFor(() => bot.entity.position.distanceTo(new Vec3(x, y + 1, z + 5)) < 2, 10_000, "tester outside");
  await room.place(true);
  await walkTo(x, z);
  await waitFor(() => bot.blockAt(new Vec3(x, y + 1, z + 2)).getProperties().open === false, 5000, "it shut behind her");
});

scenario("Pathfinding: sealed in rock 32 blocks under her goal, she digs her way up and out", async () => {
  const cx = x + 40, cz = z, top = y - 10, bottom = top - 31;
  const column = `${cx - 4} ${bottom - 1} ${cz - 4} ${cx + 4} ${top} ${cz + 4}`;
  scenarioCleanup.push(() => rcon(`fill ${column} minecraft:air`,
    `kill @e[type=minecraft:item,x=${cx - 6},y=${bottom - 2},z=${cz - 6},dx=12,dy=40,dz=12]`).catch(() => {}));
  await rcon(`fill ${column} minecraft:stone`, `fill ${cx} ${bottom} ${cz} ${cx} ${bottom + 1} ${cz} minecraft:air`,
    `give ${TESTER} minecraft:stone_pickaxe`, `tp ${TESTER} ${cx + 0.5} ${bottom} ${cz + 0.5}`);
  await waitFor(() => held("stone_pickaxe") >= 1 && bot.entity.position.y < bottom + 0.5 &&
    bot.blockAt(new Vec3(cx, bottom + 2, cz))?.name === "stone", 15_000, "sealed in the rock with a pickaxe");
  const movements = movementsRespectingProtectedBlocks();
  movements.digCost = 15;
  const previous = bot.pathfinder.movements, { searchRadius } = bot.pathfinder;
  bot.pathfinder.setMovements(movements);
  bot.pathfinder.searchRadius = 48;
  scenarioCleanup.push(() => { bot.pathfinder.setMovements(previous); bot.pathfinder.searchRadius = searchRadius; });
  await withTimeoutMs(bot.pathfinder.goto(new goals.GoalNear(cx, top + 1, cz, 1)), 240_000, () => bot.pathfinder.setGoal(null));
  assert(bot.entity.position.y >= top + 0.5, `she is up on top of the rock: y=${bot.entity.position.y.toFixed(1)}, top ${top + 1}`);
});

scenario("Pens (cost-based): a fence is never dug through, even when it's the only way out", async () => {
  // Real incident, 2026-11-01: Amy, netherite axe in hand, cut through a pen fence because the
  // pen stood against the shelters and the only way round was through it. Generic movement-cost
  // avoidance (unchanged, swim-movements.js) -- not this phase's own stronger, position-based
  // isPenFence() protection for a bot's OWN built pen, exercised separately in the ranching scenario.
  const ring = [];
  for (let dx = -2; dx <= 2; dx++) for (let dz = -2; dz <= 2; dz++) {
    if (Math.abs(dx) === 2 || Math.abs(dz) === 2) ring.push([dx, dz]);
  }
  await rcon(`fill ${x - r + 1} ${y + 1} ${z - 3} ${x + r - 1} ${y + 4} ${z - 3} minecraft:bedrock`,
    `fill ${x - r + 1} ${y + 1} ${z + 3} ${x + r - 1} ${y + 4} ${z + 3} minecraft:bedrock`,
    ...ring.filter(([dx, dz]) => !(dx === 2 && dz === 0)).map(([dx, dz]) => `setblock ${x + dx} ${y + 1} ${z + dz} minecraft:birch_fence`),
    `setblock ${x + 2} ${y + 1} ${z} minecraft:birch_fence_gate[facing=east]`,
    `give ${TESTER} minecraft:netherite_axe`);
  await waitFor(() => bot.blockAt(new Vec3(x + 2, y + 1, z))?.name === "birch_fence_gate" && held("netherite_axe") === 1,
    8000, "pen laid, axe in hand");
  await bot.equip(bot.inventory.items().find((i) => i.name === "netherite_axe"), "hand");
  const movements = movementsRespectingProtectedBlocks();
  movements.digCost = 15;
  const previous = bot.pathfinder.movements;
  bot.pathfinder.setMovements(movements);
  scenarioCleanup.push(() => bot.pathfinder.setMovements(previous));
  await withTimeoutMs(bot.pathfinder.goto(new goals.GoalBlock(x - 6, y + 1, z)), 30_000, () => bot.pathfinder.setGoal(null))
    .catch(() => {}); // no way there without breaking the pen: not getting there is the right answer
  const broken = ring.filter(([dx, dz]) => !/fence/.test(bot.blockAt(new Vec3(x + dx, y + 1, z + dz))?.name ?? ""));
  assert.deepEqual(broken, [], `fences dug out: ${JSON.stringify(broken)}`);
});

// ---- mining/chests ---------------------------------------------------------------------------

scenario("Mining: exposed stone is mined before nearer buried stone", async () => {
  const buried = new Vec3(x + 2, y + 2, z + 2), open = new Vec3(x + 7, y + 1, z);
  await rcon(`fill ${x + 1} ${y + 1} ${z + 1} ${x + 3} ${y + 3} ${z + 3} minecraft:dirt`,
    `setblock ${buried.x} ${buried.y} ${buried.z} minecraft:stone`,
    `setblock ${open.x} ${open.y} ${open.z} minecraft:stone`,
    `give ${TESTER} minecraft:stone_pickaxe`);
  await waitFor(() => bot.blockAt(buried)?.name === "stone" && bot.blockAt(open)?.name === "stone" && held("stone_pickaxe") === 1,
    8000, "buried and open stone placed, pickaxe in hand");
  const result = await runCommandBounded("!collectBlocks", ["stone", 1]);
  assert.doesNotMatch(result, /error/i, result);
  assert.equal(bot.blockAt(open)?.name, "air", "the stone standing in the open was mined");
  assert.equal(bot.blockAt(buried)?.name, "stone", "the nearer buried stone was left alone");
});

scenario("Mining: a whole trunk is felled in one collect even when path searches time out", async () => {
  await rcon(`fill ${x + 4} ${y + 1} ${z} ${x + 4} ${y + 4} ${z} minecraft:birch_log`,
             `fill ${x + 3} ${y + 4} ${z - 1} ${x + 5} ${y + 4} ${z + 1} minecraft:birch_leaves[persistent=true] keep`);
  await waitFor(() => bot.blockAt(new Vec3(x + 4, y + 4, z))?.name === "birch_log", 10_000, "trunk to appear");
  const savedThink = bot.pathfinder.thinkTimeout;
  bot.pathfinder.thinkTimeout = 1;
  try {
    const result = await runCommandBounded("!collectBlocks", ["birch_log", 4], 60_000);
    assert.doesNotMatch(result, /error/i, result);
  } finally {
    bot.pathfinder.thinkTimeout = savedThink;
  }
  const logCount = () => bot.inventory.items().filter((i) => i.name.endsWith("_log")).reduce((n, i) => n + i.count, 0);
  await waitFor(() => logCount() >= 4, 10_000, "all four logs picked up");
});

scenario("Chests: a mixed-species stack is withdrawn across types", async () => {
  await placeChest(3, 0, [["oak_log", 2], ["birch_log", 2]]);
  const result = await runCommandBounded("!collectBlocks", ["oak_log", 4]);
  assert.doesNotMatch(result, /error/i, result);
  const logCount = () => bot.inventory.items().filter((i) => i.name.endsWith("_log")).reduce((n, i) => n + i.count, 0);
  assert.equal(logCount(), 4, "2 oak + 2 birch taken");
  assert.equal(bot.currentWindow, null, "chest closed afterwards");
});

scenario("Chests: logs stored with the other logs, then two chests of logs become one in full stacks", async () => {
  const E = [2, 0], L = [-6, 0], S = [6, 6]; // L is the nearer of the two log chests
  await placeChest(...E, []);
  await placeChest(...L, [["birch_log", 30], ["birch_log", 10]]);
  await placeChest(...S, [["oak_log", 10], ["birch_log", 30]]);
  await worldMemory.recordChestSnapshot({ x: x + L[0], y: y + 1, z: z + L[1] }, [{ name: "birch_log", count: 40 }], 27);
  await worldMemory.recordChestSnapshot({ x: x + S[0], y: y + 1, z: z + S[1] }, [{ name: "oak_log", count: 10 }, { name: "birch_log", count: 30 }], 27);

  await rcon(`give ${TESTER} minecraft:spruce_log 5`);
  await waitFor(() => held("spruce_log") >= 5, 8000, "spruce logs");
  const stored = await runCommand("!putInChest", ["spruce_log", 5]);
  assert.doesNotMatch(stored, /error/i, stored);
  const chestItems = async ([dx, dz]) => {
    const out = await rcon(`data get block ${x + dx} ${y + 1} ${z + dz} Items`);
    return [...out.matchAll(/\{[^{}]*\}/g)].map(([s]) => ({
      id: s.match(/id: "minecraft:(\w+)"/)?.[1], count: Number(s.match(/count: (\d+)/)?.[1]) })).filter((i) => i.id);
  };
  assert.equal((await chestItems(E)).length, 0, "the nearest chest, empty, was passed over");
  const inL = await chestItems(L);
  assert(inL.some((i) => i.id === "spruce_log" && i.count === 5), `spruce went in with the birch: ${JSON.stringify(inL)}`);

  const moved = await runCommand("!consolidateChests");
  assert.doesNotMatch(moved, /error/i, moved);
  const after = await chestItems(L);
  const counts = (id) => after.filter((i) => i.id === id).map((i) => i.count).sort((a, b) => b - a);
  assert.deepEqual(counts("birch_log"), [64, 6], `birch in full stacks: ${JSON.stringify(after)}`);
  assert.deepEqual(counts("oak_log"), [10], "the oak came over too");
  assert.equal((await chestItems(S)).length, 0, "the smaller pile's chest is empty");
});

// ---- access (skills.js 1.7.2's wouldBlockAccess fix) ----------------------------------------

scenario("Access: placing a block directly over a chest refuses -- it would seal the lid", async () => {
  await rcon(`setblock ${x} ${y} ${z} minecraft:chest`);
  await waitFor(() => bot.blockAt(new Vec3(x, y, z))?.name === "chest", 5000, "the chest");
  const result = await skills.placeBlock(bot, "cobblestone", x, y + 1, z);
  assert.equal(result, false, "must refuse, not seal the chest's own lid");
  assert.equal(bot.blockAt(new Vec3(x, y + 1, z))?.name, "air", "nothing was placed over the chest");
});

scenario("Access: a cover block over a chest is dug out, and the chest opens afterward", async () => {
  await placeChest(3, 0, [["bread", 1]]);
  await rcon(`give ${TESTER} minecraft:diamond_pickaxe`,
             `setblock ${x + 3} ${y + 2} ${z} minecraft:cobblestone`);
  await waitFor(() => bot.blockAt(new Vec3(x + 3, y + 2, z))?.name === "cobblestone", 5000, "the chest covered");
  const broken = await skills.breakBlockAt(bot, x + 3, y + 2, z);
  assert.equal(broken, true, "the cover block comes out");
  await waitFor(() => bot.blockAt(new Vec3(x + 3, y + 2, z))?.name === "air", 10_000, "the cobblestone gone");
  assert.equal(bot.blockAt(new Vec3(x + 3, y + 1, z))?.name, "chest", "the chest itself is untouched");
  const loot = await runCommand("!takeFromChest", ["bread", 1]);
  assert.doesNotMatch(loot, /error/i, loot);
});

// ---- smelt (skills.js 1.7.0's furnace-reuse/fuel fixes, Phase 31) ---------------------------

scenario("Smelt: one furnace action collects the entire three-ingot batch", async () => {
  const furnace = new Vec3(x + 2, y + 1, z);
  try {
    await rcon(`setblock ${furnace.x} ${furnace.y} ${furnace.z} minecraft:furnace`,
      `give ${TESTER} minecraft:raw_iron 3`, `give ${TESTER} minecraft:coal 1`);
    await waitFor(() => held("raw_iron") === 3 && held("coal") === 1, 5000, "ore and fuel");
    await waitFor(() => bot.blockAt(furnace)?.name === "furnace", 5000, "the furnace");
    const result = await runCommand("!smeltItem", ["raw_iron", 3]);
    assert.doesNotMatch(result, /error/i, result);
    assert.match(await rcon(`clear ${TESTER} minecraft:iron_ingot 0`), /Found 3 matching/);
  } finally {
    await rcon(`setblock ${furnace.x} ${furnace.y} ${furnace.z} minecraft:air`);
  }
});

// ---- torches (modes.js's real torch_placing reflex, 6-block spacing, no darkness check) ----

scenario("Torches: the torch_placing reflex trails torches down a dark tunnel at a real spacing", async () => {
  restoreFloor();
  const [x0, x1] = [x - 8, x + 8];
  await rcon(
    `fill ${x - r} ${y} ${z - r} ${x + r} ${y} ${z + r} minecraft:deepslate`,
    `fill ${x0 - 1} ${y} ${z - 1} ${x1 + 1} ${y + 3} ${z + 1} minecraft:deepslate`,
    `fill ${x0} ${y + 1} ${z} ${x1} ${y + 2} ${z} minecraft:air`,
  );
  scenarioCleanup.push(() => rcon(`fill ${x0 - 1} ${y + 1} ${z - 1} ${x1 + 1} ${y + 3} ${z + 1} minecraft:air`).catch(() => {}));

  await rcon(`give ${TESTER} minecraft:torch 16`);
  await waitFor(() => held("torch") >= 16, 8000, "torches in hand");
  useReflexes();
  const placedAt = [];
  for (let step = 0; step <= 16; step += 3) {
    await rcon(`tp ${TESTER} ${x0 + step} ${y + 1} ${z}`);
    await waitFor(() => Math.abs(bot.entity.position.x - (x0 + step + 0.5)) < 1.5, 10_000, `tester at step ${step}`);
    await sleep(600); // a real reflex tick, plus the server's own light update for a placed torch
    const here = new Vec3(x0 + step, y + 1, z);
    if (bot.blockAt(here)?.name === "torch" && !placedAt.some((p) => p.equals(here))) placedAt.push(here);
  }
  assert(placedAt.length >= 2, `more than one torch down a 17-block tunnel: ${placedAt.map(String).join(" ")}`);
  for (let i = 1; i < placedAt.length; i++) {
    assert(placedAt[i].distanceTo(placedAt[i - 1]) > 5.999, `at least 6 blocks apart: ${placedAt[i - 1]} -> ${placedAt[i]}`);
  }
});

// ---- shelter (shelter-skills.js, new -- Phase 38) -------------------------------------------

scenario("Shelter: builds a sealed shelter (walls, roof, a real door, a bed) from nothing", async () => {
  const shelterSkills = await import("../shelter-skills.js");
  const home = new Vec3(x - 4, y + 1, z - 4);
  bot.spawnPoint = home;
  await rcon(`give ${TESTER} minecraft:cobblestone 160`, `give ${TESTER} minecraft:oak_door 1`, `give ${TESTER} minecraft:white_bed 1`);
  await waitFor(() => held("cobblestone") >= 150 && held("oak_door") >= 1 && held("white_bed") >= 1, 8000, "materials, a door, and a bed");
  const built = await shelterSkills.buildShelter(bot, { at: { x: home.x, y: home.y, z: home.z } });
  // buildShelter() already runs the identical shelterRoomsNear()/holes check internally before
  // ever returning true -- a passing result here is that same real verification, not a bare
  // placement-call return value trusted on faith.
  assert.equal(built, true, bot.output);
  const doorPos = home.offset(1, 0, 5);
  assert.match(bot.blockAt(doorPos)?.name ?? "", /_door$/, "a real door seals the doorway");
});

scenario("Shelter: a hole knocked in a built shelter is found and patched", async () => {
  const shelterSkills = await import("../shelter-skills.js");
  const home = new Vec3(x - 4, y + 1, z - 4);
  bot.spawnPoint = home;
  await rcon(`give ${TESTER} minecraft:cobblestone 160`, `give ${TESTER} minecraft:oak_door 1`, `give ${TESTER} minecraft:white_bed 1`);
  await waitFor(() => held("cobblestone") >= 150 && held("oak_door") >= 1 && held("white_bed") >= 1, 8000, "materials, a door, and a bed");
  const built = await shelterSkills.buildShelter(bot, { at: { x: home.x, y: home.y, z: home.z } });
  assert.equal(built, true, bot.output);

  const hole = home.offset(-1, 1, 2);
  await rcon(`setblock ${hole.x} ${hole.y} ${hole.z} minecraft:air`);
  await waitFor(() => bot.blockAt(hole)?.boundingBox !== "block", 5000, "the hole to appear");
  await rcon(`give ${TESTER} minecraft:cobblestone 4`);
  await waitFor(() => held("cobblestone") >= 4, 5000, "a little more cobblestone to repair with");

  const repaired = await shelterSkills.repairShelter(bot, { near: { x: home.x, y: home.y, z: home.z } });
  assert.equal(repaired, true, bot.output);
  assert.equal(bot.blockAt(hole)?.boundingBox, "block", "the hole is filled back in");
});

// ---- pens/ranching (ranching-skills.js, new -- Phase 39) -------------------------------------

scenario("Ranching: builds a pen whose own fence is protected, herds a cow in, and breeds a baby", async () => {
  const ranchingSkills = await import("../ranching-skills.js");
  scenarioCleanup.push(() => rcon(`kill @e[type=minecraft:cow,x=${x - r},y=${y},z=${z - r},dx=${2 * r},dy=6,dz=${2 * r}]`).catch(() => {}));
  await rcon(`give ${TESTER} minecraft:oak_fence 20`, `give ${TESTER} minecraft:oak_fence_gate 1`, `give ${TESTER} minecraft:wheat 16`);
  await waitFor(() => held("oak_fence") >= 15 && held("oak_fence_gate") >= 1 && held("wheat") >= 16, 8000, "pen materials and feed");

  const built = await ranchingSkills.buildPen(bot, "cow", 5);
  assert.equal(built, true, bot.output);
  const pen = await worldMemory.findNearby("pen", bot.entity.position, 24);
  assert(pen, "the pen's location was remembered");

  // The real incident this phase's own isPenFence() closes: an axe-wielding bot must never be
  // able to dig through its OWN pen's fence, no matter what movement setup she's using.
  const fenceCell = new Vec3(Math.round(pen.x) - 2, Math.round(pen.y), Math.round(pen.z));
  assert.equal(isPenFence(fenceCell), true, "a built pen's own fence cells are registered as protected");

  await rcon(`summon minecraft:cow ${pen.x + 0.5} ${pen.y} ${pen.z + 0.5} {Tags:["${TAG}"],PersistenceRequired:1b}`,
    `summon minecraft:cow ${x + 5} ${y + 1} ${z + 5} {Tags:["${TAG}"],PersistenceRequired:1b}`);
  await waitFor(() => Object.values(bot.entities).filter((e) => e.name === "cow").length >= 2, 10_000, "two cows");
  const herded = await ranchingSkills.herdToPen(bot, "cow");
  assert.equal(herded, true, bot.output);

  const bred = await ranchingSkills.breedAnimals(bot, "cow");
  // Not a hard requirement that a baby appears THIS call (vanilla's own breeding cooldown) --
  // both outcomes are honest, non-error results; the point is it never throws and never claims
  // a kill/placement that didn't happen.
  assert.match(bot.output, /baby cow was born|fed two cow, but no baby yet/i, bot.output);
});

// ---- farming (skills.js 1.9.0's harvestRipeCrops/startFarmPlot, new -- Phase 40) ------------

scenario("Farming: plants a plot, then harvests the ripe crop and replants it", async () => {
  restoreFloor();
  await rcon(`fill ${x + 1} ${y} ${z + 1} ${x + 5} ${y} ${z + 5} minecraft:dirt`);
  await rcon(`give ${TESTER} minecraft:wooden_hoe`, `give ${TESTER} minecraft:wheat_seeds 8`,
    `tp ${TESTER} ${x + 1} ${y + 1} ${z + 1}`);
  await waitFor(() => held("wheat_seeds") >= 8 && bot.entity.position.distanceTo(new Vec3(x + 1, y + 1, z + 1)) < 2, 8000, "hoe, seeds, in place");
  const planted = await skills.startFarmPlot(bot, "wheat_seeds", 3, 3);
  assert(planted > 0, `planted: ${planted} (${bot.output})`);

  let ripened = 0;
  for (let dx = 0; dx < 3; dx++) {
    for (let dz = 0; dz < 3; dz++) {
      const crop = bot.blockAt(new Vec3(x + 1 + dx, y + 1, z + 1 + dz));
      if (crop?.name === "wheat") { await rcon(`setblock ${crop.position.x} ${crop.position.y} ${crop.position.z} minecraft:wheat[age=7]`); ripened++; }
    }
  }
  assert(ripened > 0, "at least one real planted wheat crop to ripen");
  await waitFor(() => bot.blockAt(new Vec3(x + 1, y + 1, z + 1))?.getProperties?.().age === 7 ||
    [...Array(3).keys()].some((dx) => [...Array(3).keys()].some((dz) =>
      Number(bot.blockAt(new Vec3(x + 1 + dx, y + 1, z + 1 + dz))?.getProperties?.().age) === 7)), 5000, "a ripe crop to register");

  const harvested = await skills.harvestRipeCrops(bot, 8);
  assert.equal(harvested, true, bot.output);
  assert(held("wheat") >= 1, "wheat picked up");
});

// ---- bed placement (skills.js 1.8.0's placeBed, new -- Phase 37) ----------------------------

scenario("Beds: places a bed in a clear, open spot near home", async () => {
  const home = new Vec3(x + 3, y + 1, z + 3);
  bot.spawnPoint = home;
  await rcon(`give ${TESTER} minecraft:white_bed`);
  await waitFor(() => held("white_bed") >= 1, 5000, "a bed to place");
  const result = await skills.placeBed(bot);
  assert.equal(result, true, bot.output);
});

scenario("Beds: a cow on the best spot is skipped in favour of the next clear candidate", async () => {
  const home = new Vec3(x - 4, y + 1, z - 4);
  bot.spawnPoint = home;
  scenarioCleanup.push(() => rcon(`kill @e[type=minecraft:cow,x=${x - r},y=${y},z=${z - r},dx=${2 * r},dy=6,dz=${2 * r}]`).catch(() => {}));
  await rcon(`give ${TESTER} minecraft:white_bed`,
    `summon minecraft:cow ${home.x + 0.5} ${home.y} ${home.z + 0.5} {NoAI:1b,Tags:["${TAG}"],PersistenceRequired:1b}`);
  await waitFor(() => held("white_bed") >= 1 && Object.values(bot.entities).some((e) => e.name === "cow"), 8000, "a bed, and a cow in the way");
  const result = await skills.placeBed(bot);
  assert.equal(result, true, bot.output);
  assert.equal(bot.blockAt(home)?.name?.endsWith("_bed") ?? false, false, "did not place on the cell the cow stands in");
});

// ---- farming/shelter floor helper --------------------------------------------------------------

const restoreFloor = () => scenarioCleanup.push(() => rcon(
  `fill ${x - r + 1} ${y} ${z - r + 1} ${x + r - 1} ${y} ${z + r - 1} minecraft:sea_lantern`,
  `fill ${x - r + 1} ${y - 1} ${z - r + 1} ${x + r - 1} ${y - 1} ${z + r - 1} minecraft:air`,
  `kill @e[type=minecraft:item,x=${x - r},y=${y - 2},z=${z - r},dx=${2 * r},dy=8,dz=${2 * r}]`).catch(() => {}));

// ---- runner -------------------------------------------------------------------------------------
const bot = mineflayer.createBot({ host: HOST, port: PORT, username: TESTER, auth: "offline" });
bot.loadPlugin(pathfinder);
bot.loadPlugin(collectBlockPkg.plugin);
bot.loadPlugin(pvpPkg.plugin);

// Same shim index.js itself installs (skills.js's execution-context contract) -- see its own
// 4.15.0 header. Built here directly rather than imported, since index.js never exports it.
const modesByName = Object.fromEntries(MODES.map((m) => [m.name, m]));
bot.modes = {
  pause(name) {
    const m = modesByName[name];
    if (m && m._savedOn === undefined) { m._savedOn = m.on; m.on = false; }
  },
  unpause(name) {
    const m = modesByName[name];
    if (m && m._savedOn !== undefined) { m.on = m._savedOn; m._savedOn = undefined; }
  },
  isOn(name) { return !!modesByName[name]?.on; },
};
bot.interrupt_code = false;
bot.output = "";

// Starts modes.js's real reflex tick independently of any command call -- needed for the one
// scenario exercising torch_placing, which only ever fires from runModes(), never performCommand.
function useReflexes() {
  const interval = setInterval(() => { runModes(bot).catch(() => {}); }, 400);
  scenarioCleanup.push(() => clearInterval(interval));
}

let failed = 0;
let ran = 0;
try {
  await new Promise((resolve, reject) => {
    bot.once("spawn", resolve);
    bot.once("kicked", (reason) => reject(new Error(`kicked: ${JSON.stringify(reason)}`)));
    bot.once("error", reject);
    setTimeout(() => reject(new Error("no spawn within 30s")), 30_000);
  });
  // setupPathfinding() is what index.js actually wires up on every real bot -- the raw
  // `new Movements(bot)` this used to install instead gave the test bot none of production's
  // stuck-loop safety nets (STUCK_BURST_THRESHOLD/DIG_ERROR_BURST_THRESHOLD, which force-abandon
  // a goal stuck in a success->stuck->success loop) or its path_update/path_reset diagnostic
  // logging, so a scenario hitting that exact pathology hung silently until the external 900s
  // `timeout` killed it instead of self-aborting in seconds like production does. Also installs
  // installDoorSupport()/installSteppedGoto() itself, so the separate calls to those below are
  // gone too (calling them twice would double-register their listeners).
  setupPathfinding(bot, { username: TESTER });
  // setupPathfinding() leaves canDig at the library default (true, right for production bots
  // that need to dig ore/terrain) -- this harness's own baseline is deliberately off instead, so
  // scenarios opt INTO digging explicitly (movementsRespectingProtectedBlocks()'s header above
  // documents why: a scenario that silently inherited digging-on once caused a real false pass).
  bot.pathfinder.movements.canDig = false;
  installEnchantsFix(bot);
  console.log(`connected as ${TESTER} to ${HOST}:${PORT} (${bot.version})`);
  await buildArena();

  for (const s of scenarios) {
    if (filters.length && !filters.some((f) => s.name.toLowerCase().includes(f.toLowerCase()))) continue;
    ran++;
    try {
      await resetTester();
      await s.fn();
      console.log(`PASS: ${s.name}`);
    } catch (err) {
      failed++;
      console.log(`FAIL: ${s.name}\n      ${err.message}`);
    } finally {
      while (scenarioCleanup.length) scenarioCleanup.pop()();
    }
  }
} catch (err) {
  failed++;
  console.log(`FAIL: live test setup -- ${err.message}`);
} finally {
  try {
    await rcon(`kill @e[tag=${TAG}]`, `clear ${TESTER}`, `forceload remove ${x - r} ${z - r} ${x + r} ${z + r}`);
  } catch (err) {
    console.log(`cleanup failed: ${err.message}`);
  }
  bot.quit();
}
console.log(`${ran - failed}/${ran} live scenarios passed.`);
process.exit(failed ? 1 : 0);
