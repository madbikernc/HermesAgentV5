// Version: 1.0.3
//
// 1.0.3 (2026-11-30, found by actually RUNNING the live build-shelter scenario, after 1.0.2):
// even in raster order, a cell can still fail "nothing to place on" if the neighbour it would
// have built off is further along in the SAME pass, not yet placed when this cell's own turn
// comes. Added a full second sweep over whatever is still missing after the first complete pass,
// once every other cell (including ones later in raster order) has had its own turn.
//
// 1.0.2 (2026-11-30, found by actually RUNNING the live build-shelter scenario): footprintPositions()
// interleaved floor/roof/walls per column, so every roof cell was attempted before any wall or
// neighbouring roof cell existed to build off -- systematic "nothing to place on" failures across
// the entire roof, confirmed live. Reordered into three full passes (floor, then walls, then
// roof); see its own updated header for the full reasoning.
//
// 1.0.1 (2026-11-30, found by actually RUNNING the live build-shelter scenario): buildShelter()
// checked shelterRoomsNear() immediately after placing the door, with no room-not-found of this
// cause at all -- a real door's own `facing` block-update packet can land a moment after the
// placement call resolves, and shelter.js's doorPassageSides() treats a door with no usable
// facing yet as not a real doorway, finding no room at all (the same settling lesson the old
// architecture's own tests already recorded for this exact situation). Added a short settle wait,
// and moved the structural seal check BEFORE the bed placement attempt, so the two concerns don't
// get conflated: the shell's own integrity no longer depends on whether placing the bed succeeds.
//
// New capability, not ported: MINECRAFT_BOTS_RESTART_PLAN.md Phase 38. shelter.js has real,
// working shelter/hole DETECTION (refreshLivingSpace, shelterRoomsNear, holesIn) but nothing that
// ever BUILDS or PATCHES one -- confirmed by grep before writing a line here. Only the archived
// services/minecraft-bots-archive-11-2026/ engine is off-limits to copy from; its old
// shelter-building code was read for lessons (a 2x3+ room so a real door and a bed both fit, a
// doorway needing its own two height-cells left for an actual door rather than a bare gap, a
// lintel above the doorway staying solid, checking a whole apron of ground before committing) but
// nothing here is copied from it, and this is a deliberately smaller, individual-shelter-only
// design -- no communal/multi-bot variant, no reface_shelter material-swap, no door-facing-repair
// pass. Door facing is left to real placement mechanics (the server decides it from where the bot
// is standing when the door goes in, not fully controllable from a single placeBlock call) --
// success here is verified by shelterRoomsNear/holesIn reading the room as real and sealed, with
// a real door and bed present, not by asserting an exact facing value.
//
// Calls into live skills.js/world.js/shelter.js/action-vocab.js primitives throughout; nothing
// here duplicates detection logic shelter.js already has.

import * as skills from "./skills.js";
import * as world from "./world.js";
import { refreshLivingSpace, shelterRoomsNear } from "./shelter.js";
import { isProtectedBlockName } from "./action-vocab.js";
import { Vec3 } from "vec3";

const { log, placeBlock, goToPosition, placeBed } = skills;

const ROOM_WIDTH = 4; // interior, along X
const ROOM_DEPTH = 5; // interior, along Z
const ROOM_HEIGHT = 3; // interior, along Y
const DOOR_X = 1; // a middle-ish column of the south wall, not a corner

// A small, hand-picked allowlist (same convention as action-vocab.js's own SMELT_RECIPES/
// FOOD_NAMES) -- plain, structural blocks only, never anything protected/valuable/falling.
const SAFE_WALL_BLOCKS = new Set([
  "cobblestone", "stone", "stone_bricks", "deepslate_bricks", "dirt",
  "oak_planks", "spruce_planks", "birch_planks", "jungle_planks", "acacia_planks",
  "dark_oak_planks", "mangrove_planks", "cherry_planks", "bamboo_planks",
  "crimson_planks", "warped_planks",
]);

function isSafeWallMaterial(name) {
  return SAFE_WALL_BLOCKS.has(name);
}

function heldCount(bot, name) {
  return bot.inventory.items().filter((i) => i.name === name).reduce((n, i) => n + i.count, 0);
}

function bestHeldWallMaterial(bot) {
  return bot.inventory.items().find((i) => isSafeWallMaterial(i.name))?.name ?? null;
}

// Every position the shelter's floor, walls and roof occupy, door gap excluded -- shared by the
// material-count check and the real build loop so they can never drift out of sync with each
// other. Three separate full passes -- floor, then every wall, then every roof cell -- not
// interleaved per column (this function's own first version): a roof cell needs either a solid
// wall-top directly beneath it or an already-placed neighbouring roof cell to build off, and
// interleaving meant every single roof cell was attempted before either existed anywhere in the
// structure, failing almost everywhere. Found live, not guessed -- a real run showed systematic
// "nothing to place on" failures across the entire roof. Raster order (dx outer, dz inner) within
// each pass means a cell always has a just-placed neighbour to its west by the time it's reached.
function* footprintPositions(corner) {
  for (let dx = -1; dx <= ROOM_WIDTH; dx++) {
    for (let dz = -1; dz <= ROOM_DEPTH; dz++) {
      yield { pos: corner.offset(dx, -1, dz), placeOn: "top" }; // floor
    }
  }
  for (let dx = -1; dx <= ROOM_WIDTH; dx++) {
    for (let dz = -1; dz <= ROOM_DEPTH; dz++) {
      const perimeter = dx === -1 || dx === ROOM_WIDTH || dz === -1 || dz === ROOM_DEPTH;
      if (!perimeter) continue;
      const doorColumn = dz === ROOM_DEPTH && dx === DOOR_X;
      for (let dy = 0; dy < ROOM_HEIGHT; dy++) {
        if (doorColumn && dy < 2) continue; // the door's own 2-high gap; the lintel at dy===2 stays solid
        yield { pos: corner.offset(dx, dy, dz), placeOn: "bottom" };
      }
    }
  }
  for (let dx = -1; dx <= ROOM_WIDTH; dx++) {
    for (let dz = -1; dz <= ROOM_DEPTH; dz++) {
      yield { pos: corner.offset(dx, ROOM_HEIGHT, dz), placeOn: "bottom" }; // roof, built up off the wall-top (perimeter) or a neighbouring roof cell (interior)
    }
  }
}

// Exported for direct testing -- pure given a corner, shared by the build loop and the material
// guard so they can never silently drift apart.
export function neededWallBlocks(corner) {
  return [...footprintPositions(corner)].length;
}

// A footprint whose ground is solid, non-protected and non-hazardous, with real clear headroom --
// not just "air with diggable ground under it" (world.getNearestFreeSpace's own, looser check).
// Exported for direct testing.
export function footprintIsClear(bot, corner) {
  for (let dx = 0; dx < ROOM_WIDTH; dx++) {
    for (let dz = 0; dz < ROOM_DEPTH; dz++) {
      const ground = bot.blockAt(corner.offset(dx, -1, dz));
      if (!ground || ground.boundingBox !== "block" || isProtectedBlockName(ground.name)) return false;
      if (ground.name === "lava" || ground.name === "water") return false;
      for (let dy = 0; dy < ROOM_HEIGHT; dy++) {
        const cell = bot.blockAt(corner.offset(dx, dy, dz));
        if (cell && (cell.name === "lava" || cell.name === "water")) return false;
      }
    }
  }
  return true;
}

function overlapsExistingRoom(corner, rooms) {
  return rooms.some((room) => [...room.shell].some((key) => {
    const [x, , z] = key.split(",").map(Number);
    return x >= corner.x - 1 && x <= corner.x + ROOM_WIDTH && z >= corner.z - 1 && z <= corner.z + ROOM_DEPTH;
  }));
}

/** Search outward in rings for a clear, flat site for a new shelter. Returns the interior's SW floor-level corner, or null. */
export function findShelterSite(bot, { radius = 32 } = {}) {
  const origin = (bot.spawnPoint ?? bot.entity.position).floored();
  const existingRooms = shelterRoomsNear(bot, origin, radius);
  for (let r = 2; r <= radius; r += 2) {
    for (let dx = -r; dx <= r; dx++) {
      for (let dz = -r; dz <= r; dz++) {
        if (Math.max(Math.abs(dx), Math.abs(dz)) !== r) continue; // only this ring's edge
        const corner = origin.offset(dx, 0, dz);
        if (overlapsExistingRoom(corner, existingRooms)) continue;
        if (footprintIsClear(bot, corner)) return corner;
      }
    }
  }
  return null;
}

/** Build a sealed shelter (floor, walls, roof, a real door, a bed) near home, or at a given spot. */
export async function buildShelter(bot, { at = null, radius = 32 } = {}) {
  const near = at ? new Vec3(at.x, at.y, at.z) : (bot.spawnPoint ?? bot.entity.position);
  if (shelterRoomsNear(bot, near, 6).length > 0) {
    log(bot, "Already have a shelter nearby -- not building a redundant one.");
    return false;
  }
  const doorItem = bot.inventory.items().find((item) => item.name.endsWith("_door"));
  if (!doorItem) {
    log(bot, "Need a door (craft one first) before building a shelter.");
    return false;
  }
  const corner = at ? new Vec3(at.x, at.y, at.z) : findShelterSite(bot, { radius });
  if (!corner) {
    log(bot, "Could not find a clear, flat site for a shelter nearby.");
    return false;
  }
  const wallMaterial = bestHeldWallMaterial(bot);
  const needed = neededWallBlocks(corner);
  if (!wallMaterial || heldCount(bot, wallMaterial) < needed) {
    log(bot, `Need about ${needed} building blocks (cobblestone, stone, dirt, or planks) to build a shelter; don't have enough of one kind.`);
    return false;
  }

  // A cell early in raster order can fail "nothing to place on" simply because the neighbour it
  // would have built off (to its east, say, not yet reached in this same pass) doesn't exist YET
  // -- found live, not guessed: a real run left real gaps this shape. A full second sweep over
  // just what's still missing, after every other cell in the structure has had its own turn, gives
  // each of them access to every OTHER neighbour too, not only the ones already placed when first
  // attempted.
  const stillMissing = [];
  for (const { pos, placeOn } of footprintPositions(corner)) {
    if (bot.blockAt(pos)?.boundingBox === "block") continue; // already solid -- nothing to place
    if (!(await placeBlock(bot, wallMaterial, pos.x, pos.y, pos.z, placeOn))) stillMissing.push({ pos, placeOn });
  }
  for (const { pos, placeOn } of stillMissing) {
    if (bot.blockAt(pos)?.boundingBox === "block") continue;
    await placeBlock(bot, wallMaterial, pos.x, pos.y, pos.z, placeOn);
  }
  const doorPos = corner.offset(DOOR_X, 0, ROOM_DEPTH);
  await placeBlock(bot, doorItem.name, doorPos.x, doorPos.y, doorPos.z, "bottom");
  // Real door placement creates both halves server-side in one action, but the block-update
  // packet carrying the real `facing` property can land a moment after the placement call
  // resolves -- checking immediately risks reading a door with no usable facing yet, which
  // shelter.js's doorPassageSides() treats as "not a real doorway" and skips entirely, finding no
  // room at all. Found live, not guessed (same settling lesson the old architecture's own tests
  // already recorded for this exact situation).
  await new Promise((resolve) => setTimeout(resolve, 600));

  refreshLivingSpace(bot, corner); // shelter.js's dig-protection cache is only ever populated at bot
  // spawn otherwise (confirmed by grep) -- without this a shelter built mid-session is unprotected
  // from the bot's own incidental digging until she restarts.

  const room = shelterRoomsNear(bot, corner, 6).find((r) => [...r.inside].includes(`${corner.x},${corner.y},${corner.z}`));
  if (!room || room.holes.size > 0) {
    log(bot, `Shelter built but doesn't read as fully sealed yet (${room ? room.holes.size : "not found"} holes) -- may need a repair pass.`);
    return false;
  }
  await placeBed(bot, corner.offset(1, 0, 2)); // the two rows farthest from the door; the shell
  // itself is already confirmed sealed above, independent of whether this placement succeeds.
  log(bot, `Built a sealed shelter at ${corner}.`);
  return true;
}

/** Find and patch any real holes in a shelter near home, or at a given spot. */
export async function repairShelter(bot, { near = null } = {}) {
  const point = near ? new Vec3(near.x, near.y, near.z) : (bot.spawnPoint ?? bot.entity.position);
  const rooms = shelterRoomsNear(bot, point, 16);
  if (rooms.length === 0) {
    log(bot, "No shelter found nearby to repair.");
    return false;
  }
  const damaged = rooms.filter((room) => room.holes.size > 0);
  if (damaged.length === 0) {
    log(bot, "The shelter nearby has no holes to repair.");
    return false;
  }
  const wallMaterial = bestHeldWallMaterial(bot);
  if (!wallMaterial) {
    log(bot, "No safe building material held to repair a shelter with.");
    return false;
  }

  let patched = 0, failed = 0;
  for (const room of damaged) {
    for (const key of room.holes) {
      if (heldCount(bot, wallMaterial) < 1) { failed++; continue; }
      const [hx, hy, hz] = key.split(",").map(Number);
      const ok = await placeBlock(bot, wallMaterial, hx, hy, hz, "bottom");
      if (ok) patched++; else failed++;
    }
  }
  refreshLivingSpace(bot, point);
  if (failed > 0) log(bot, `Patched ${patched} hole(s); ${failed} could not be closed (out of material, or blocked).`);
  else log(bot, `Patched ${patched} hole(s).`);
  return patched > 0;
}
