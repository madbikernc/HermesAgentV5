// Version: 1.0.0
//
// New capability, not ported: MINECRAFT_BOTS_RESTART_PLAN.md Phase 39. No pen/herding/breeding
// concept exists anywhere in the current live skills.js/commands.js/index.js -- confirmed by
// grep before writing a line here. Only the archived services/minecraft-bots-archive-11-2026/
// engine is off-limits to copy from; its old build_pen/herd_to_pen/breed logic was read for
// lessons (a saved pen location, counting animals by bounding box, a reported incident of an
// axe-wielding bot cutting through its own pen's only fence because the pen stood against the
// shelters) but nothing here is copied from it.
//
// Calls into live skills.js/world.js/world-memory.js primitives throughout. The one genuinely new
// piece is pen-fence protection, deliberately NOT owned here -- see swim-movements.js 1.10.0's own
// header for why markPenFence()/isPenFence() live there instead (avoids a real import cycle).

import * as skills from "./skills.js";
import * as world from "./world.js";
import * as worldMemory from "./world-memory.js";
import { markPenFence } from "./swim-movements.js";

const { log, placeBlock, goToPosition, equip } = skills;

// Real vanilla breeding items. Chickens are bred with seeds, not wheat -- confirmed against
// minecraft-data's own mechanics, not assumed from the mammal cases.
const BREEDING_FOOD = { cow: "wheat", sheep: "wheat", goat: "wheat", pig: "carrot", chicken: "wheat_seeds", rabbit: "carrot" };

function feedFor(species) {
  return BREEDING_FOOD[species] ?? null;
}

function heldCount(bot, name) {
  return bot.inventory.items().filter((item) => item.name === name).reduce((n, item) => n + item.count, 0);
}

function isBaby(entity) {
  return !!(entity.metadata && entity.metadata[16] === 1);
}

// Exported for direct testing -- pure. The square ring of a size x size pen centred on `center`,
// one cell per fence post (corners included once, not doubled).
export function penRingCells(center, size) {
  const half = Math.floor(size / 2);
  const cells = [];
  for (let dx = -half; dx <= half; dx++) {
    for (let dz = -half; dz <= half; dz++) {
      if (Math.abs(dx) === half || Math.abs(dz) === half) cells.push(center.offset(dx, 0, dz));
    }
  }
  return cells;
}

/** Fence off a size x size pen near home for the given species, remembered for herdToPen/breedAnimals. */
export async function buildPen(bot, species, size = 5) {
  if (!feedFor(species)) {
    log(bot, `Don't know how to pen a ${species}.`);
    return false;
  }
  const fenceItem = bot.inventory.items().find((item) => item.name.endsWith("_fence"));
  const gateItem = bot.inventory.items().find((item) => item.name.endsWith("_fence_gate"));
  const ringLength = 4 * size - 4;
  if (!fenceItem || !gateItem || heldCount(bot, fenceItem.name) < ringLength - 1) {
    log(bot, `Need ${ringLength - 1} fence and a gate to build a ${size}x${size} pen; don't have enough.`);
    return false;
  }

  const corner = world.getNearestFreeSpace(bot, size, 24);
  if (!corner) {
    log(bot, "Could not find a clear, flat site for a pen nearby.");
    return false;
  }
  const half = Math.floor(size / 2);
  const center = corner.offset(half, 0, half);
  const ring = penRingCells(center, size);
  const gateCell = ring[0];

  // The gate goes in LAST, after every other fence cell -- never fences herself in while building,
  // the same incident this phase's own markPenFence()/isPenFence() closes from the other side.
  for (const pos of ring) {
    if (pos.equals(gateCell)) continue;
    if (bot.blockAt(pos)?.boundingBox !== "block") await placeBlock(bot, fenceItem.name, pos.x, pos.y, pos.z, "bottom");
    markPenFence(pos);
  }
  await placeBlock(bot, gateItem.name, gateCell.x, gateCell.y, gateCell.z, "bottom");
  markPenFence(gateCell);

  await worldMemory.recordSightingIfNotable("pen", center);
  log(bot, `Built a ${size}x${size} pen for ${species} at ${center}.`);
  return true;
}

/** Lead the nearest matching animal to a known pen by holding its breeding food, real vanilla follow-AI does the rest. */
export async function herdToPen(bot, species) {
  const feed = feedFor(species);
  if (!feed) {
    log(bot, `Don't know how to herd a ${species}.`);
    return false;
  }
  const pen = await worldMemory.findNearby("pen", bot.entity.position, 64);
  if (!pen) {
    log(bot, `No known pen nearby to herd a ${species} into -- build one first.`);
    return false;
  }
  if (heldCount(bot, feed) < 1) {
    log(bot, `Need ${feed} in hand to lead a ${species} -- don't have any.`);
    return false;
  }
  const animal = world.getNearestEntityWhere(bot, (entity) => entity.name === species, 32);
  if (!animal) {
    log(bot, `No ${species} nearby to herd.`);
    return false;
  }

  await equip(bot, feed);
  await goToPosition(bot, animal.position.x, animal.position.y, animal.position.z, 2);
  await goToPosition(bot, pen.x, pen.y, pen.z, 1);
  log(bot, `Led a ${species} toward the pen at x:${pen.x}, y:${pen.y}, z:${pen.z}.`);
  return true;
}

/** Feed two adult animals of the same species to breed them. */
export async function breedAnimals(bot, species) {
  const feed = feedFor(species);
  if (!feed) {
    log(bot, `Don't know how to breed a ${species}.`);
    return false;
  }
  if (heldCount(bot, feed) < 2) {
    log(bot, `Need at least 2 ${feed} to breed two ${species} -- don't have enough.`);
    return false;
  }
  const adults = world.getNearbyEntities(bot, 16).filter((entity) => entity.name === species && !isBaby(entity));
  if (adults.length < 2) {
    log(bot, `Need at least 2 adult ${species} nearby to breed -- only found ${adults.length}.`);
    return false;
  }
  const babiesBefore = world.getNearbyEntities(bot, 16).filter((entity) => entity.name === species && isBaby(entity)).length;

  await equip(bot, feed);
  for (const animal of adults.slice(0, 2)) {
    await goToPosition(bot, animal.position.x, animal.position.y, animal.position.z, 2);
    await bot.useOn(animal);
  }
  await new Promise((resolve) => setTimeout(resolve, 2000)); // breeding resolves a moment after the second feed

  const babiesAfter = world.getNearbyEntities(bot, 16).filter((entity) => entity.name === species && isBaby(entity)).length;
  if (babiesAfter > babiesBefore) {
    log(bot, `A baby ${species} was born.`);
    return true;
  }
  // Not a failure -- vanilla enforces a real per-animal cooldown after breeding, so fed-but-no-baby
  // is an expected outcome sometimes, not a broken call.
  log(bot, `Fed two ${species}, but no baby yet (likely a breeding cooldown).`);
  return false;
}
