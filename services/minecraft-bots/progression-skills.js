// Version: 1.0.0
//
// 1.0.0 (2026-11-29): new. MINECRAFT_BOTS_RESTART_PLAN.md Phases 29-33 -- one orchestrating skill
// per pickaxe-tier curriculum stage (tasks/survival_progression.json), each sequencing the
// already-live skills.js/world.js primitives (which already carry their own real-state checks --
// collectBlock's canHarvest gate, digDown's lava/fall stop, craftRecipe's table-reuse logic)
// rather than reimplementing movement/mining/crafting from zero. Not a revival of
// services/minecraft-bots-archive-11-2026/'s goal engine -- these are plain async functions the
// model chooses to call via a !command (commands.js), the same contract as every skills.js
// function, not a standing priority ladder running underneath the model's own judgment.
//
// Every function here checks real state (curriculum.js's highestPickaxeTier()/real inventory
// counts) before and after acting, never a claimed or cached stage, and returns a real outcome via
// skills.js's own log()/bot.output convention -- the same "never trust a claim, check real state"
// rule this codebase uses everywhere else.

import * as skills from "./skills.js";
import * as world from "./world.js";
import { highestPickaxeTier } from "./curriculum.js";

const { log } = skills;

function hasItem(bot, name, count = 1) {
  return (world.getInventoryCounts(bot)[name] ?? 0) >= count;
}

function heldLogType(bot) {
  const counts = world.getInventoryCounts(bot);
  return Object.keys(counts).find((name) => name.endsWith("_log") && counts[name] > 0) ?? null;
}

async function gatherAnyLogs(bot, minCount) {
  if (heldLogType(bot)) return true;
  // Hop outward past !searchForBlock's own enforced 32-block minimum (commands.js) -- a fresh
  // spawn's nearest tree is not always that close.
  for (const range of [32, 64, 128]) {
    const found = world.getNearestBlocksWhere(bot, (b) => b.name.endsWith("_log"), range, 1);
    if (found.length === 0) continue;
    await skills.collectBlock(bot, found[0].name, minCount);
    if (heldLogType(bot)) return true;
  }
  return false;
}

// bot.entity.yaw (radians) converted to a horizontal look-direction vector, snapped to whichever
// cardinal axis the bot is actually facing -- not independently re-verified against a live
// server's exact yaw sign convention, but any consistent cardinal choice is equally valid here:
// the goal is just a straight branch (clean for ore spotting and the torch_placing reflex's own
// spacing check), not a specific compass heading. Exported for direct testing only
// (tests/unit/progression-skills.test.mjs) -- not called from outside this file.
export function branchDirection(bot) {
  const yaw = bot.entity.yaw;
  const dx = -Math.sin(yaw);
  const dz = -Math.cos(yaw);
  return Math.abs(dx) > Math.abs(dz) ? { x: Math.sign(dx), z: 0 } : { x: 0, z: Math.sign(dz) };
}

// --- Stage 1 (Phase 29): wooden pickaxe ----------------------------------------------------------

export async function bootstrapTools(bot) {
  /** Get a bot with nothing into a wooden pickaxe, sword, and a crafting table, in one call. */
  if (highestPickaxeTier(bot) >= 0) {
    log(bot, "Already have a pickaxe -- bootstrapTools has nothing to do.");
    return false;
  }
  if (!(await gatherAnyLogs(bot, 3))) {
    log(bot, "bootstrapTools: could not find or collect any logs nearby, even out to 128 blocks.");
    return false;
  }

  const planksType = heldLogType(bot).replace("_log", "_planks");
  await skills.craftRecipe(bot, planksType, 3);
  await skills.craftRecipe(bot, "stick", 1);
  // craftRecipe() already finds-or-places a crafting table itself (reusing a known one within
  // range before placing a new one, Phase 26) -- not duplicated here.
  if (!(await skills.craftRecipe(bot, "wooden_pickaxe", 1)) || highestPickaxeTier(bot) < 0) {
    log(bot, "bootstrapTools: could not craft a wooden pickaxe -- may need more logs or a crafting table.");
    return false;
  }
  await skills.craftRecipe(bot, "wooden_sword", 1);
  log(bot, "bootstrapTools: now holding a wooden pickaxe and sword.");
  return true;
}

// --- Stage 3 (Phase 31): iron pickaxe ------------------------------------------------------------

export async function upgradeToIron(bot) {
  /** Mine, smelt, and craft a way from a stone-tier bot to an iron pickaxe and basic armor. */
  if (highestPickaxeTier(bot) >= 2) {
    log(bot, "Already have an iron pickaxe or better -- upgradeToIron has nothing to do.");
    return false;
  }
  if (highestPickaxeTier(bot) < 0) {
    log(bot, "upgradeToIron needs at least a wooden pickaxe first -- try !bootstrapTools.");
    return false;
  }

  if (!hasItem(bot, "raw_iron", 1) && !hasItem(bot, "iron_ingot", 1)) {
    const found = await skills.collectBlock(bot, "iron_ore", 3);
    if (!found && !hasItem(bot, "raw_iron", 1)) {
      log(bot, "upgradeToIron: could not find or mine any iron ore nearby.");
      return false;
    }
  }
  if (hasItem(bot, "raw_iron", 1) && !hasItem(bot, "iron_ingot", 1)) {
    const rawCount = world.getInventoryCounts(bot)["raw_iron"] ?? 1;
    if (!(await skills.smeltItem(bot, "raw_iron", rawCount))) {
      log(bot, "upgradeToIron: could not smelt the raw iron (no furnace or fuel nearby).");
      return false;
    }
  }

  if (!(await skills.craftRecipe(bot, "iron_pickaxe", 1)) || highestPickaxeTier(bot) < 2) {
    log(bot, "upgradeToIron: could not craft an iron pickaxe -- may need more iron ingots.");
    return false;
  }
  await skills.craftRecipe(bot, "shield", 1);
  log(bot, "upgradeToIron: now holding an iron pickaxe.");
  return true;
}

// --- Stage 4 (Phase 32): diamond pickaxe ---------------------------------------------------------

export async function stripMine(bot, targetY = -59, branchLength = 20) {
  /** Descend to a real diamond-bearing depth, then branch-mine, collecting exposed ore. */
  if (highestPickaxeTier(bot) < 1) {
    log(bot, "stripMine needs at least a stone pickaxe to be worth the trip -- get one first.");
    return false;
  }

  const startY = Math.round(bot.entity.position.y);
  if (startY > targetY) {
    // digDown() already stops safely at lava, water, or a >2-block fall -- not reimplemented here.
    const clear = await skills.digDown(bot, startY - targetY);
    if (!clear) {
      log(bot, `stripMine: stopped descending early (lava, water, or a drop) at y=${Math.round(bot.entity.position.y)}, short of the target y=${targetY}.`);
    }
  }
  const actualY = Math.round(bot.entity.position.y);
  if (Math.abs(actualY - targetY) > 3) {
    log(bot, `stripMine: ended up at y=${actualY}, too far from the target y=${targetY} to branch-mine safely here.`);
    return false;
  }

  const start = bot.entity.position.clone();
  const dir = branchDirection(bot);
  let collected = 0;
  for (let i = 1; i <= branchLength; i++) {
    if (bot.interrupt_code) break;
    const pos = start.offset(dir.x * i, 0, dir.z * i);
    await skills.breakBlockAt(bot, pos.x, pos.y, pos.z);
    await skills.breakBlockAt(bot, pos.x, pos.y + 1, pos.z);
    await skills.goToPosition(bot, pos.x, pos.y, pos.z, 0);
    for (const ore of ["diamond_ore", "iron_ore", "gold_ore", "redstone_ore", "lapis_ore", "coal_ore"]) {
      if (world.getNearestBlock(bot, ore, 3) && (await skills.collectBlock(bot, ore, 1))) collected++;
    }
  }
  // Lighting is left to modes.js's own torch_placing reflex, which runs on its own independent
  // tick (runModes(), separate from this call) and already uses the same spacing math a torch
  // trail needs here -- duplicating it would just fight the existing reflex.
  log(bot, `stripMine: branch-mined ${branchLength} blocks at y=${actualY}, collected ${collected} ore block(s).`);
  return collected > 0;
}

// --- Stage 5 (Phase 33): netherite ---------------------------------------------------------------

export async function buildNetherPortal(bot) {
  /** Place and light a 4x5 obsidian frame. Requires a diamond pickaxe to mine the obsidian. */
  if (highestPickaxeTier(bot) < 3) {
    log(bot, "buildNetherPortal needs a diamond pickaxe to mine obsidian.");
    return false;
  }
  if (!hasItem(bot, "obsidian", 10)) {
    const have = world.getInventoryCounts(bot)["obsidian"] ?? 0;
    await skills.collectBlock(bot, "obsidian", 10 - have);
    if (!hasItem(bot, "obsidian", 10)) {
      log(bot, "buildNetherPortal: could not collect enough obsidian (a 4x5 frame needs 10).");
      return false;
    }
  }
  if (!hasItem(bot, "flint_and_steel", 1)) {
    log(bot, "buildNetherPortal: no flint and steel to light the portal.");
    return false;
  }

  const base = bot.entity.position.floored();
  for (let h = 0; h < 5; h++) {
    await skills.placeBlock(bot, "obsidian", base.x, base.y + h, base.z, "bottom", true);
    await skills.placeBlock(bot, "obsidian", base.x + 3, base.y + h, base.z, "bottom", true);
  }
  for (let w = 1; w <= 2; w++) {
    await skills.placeBlock(bot, "obsidian", base.x + w, base.y, base.z, "bottom", true);
    await skills.placeBlock(bot, "obsidian", base.x + w, base.y + 4, base.z, "bottom", true);
  }

  const frame = world.getNearestBlock(bot, "obsidian", 6);
  if (!frame) {
    log(bot, "buildNetherPortal: lost track of the frame after placing it.");
    return false;
  }
  const lit = await skills.useToolOnBlock(bot, "flint_and_steel", frame);
  log(bot, lit ? "buildNetherPortal: frame placed and lit." : "buildNetherPortal: frame placed, but could not light it.");
  return lit;
}

// Exported for direct testing only (tests/unit/progression-skills.test.mjs) -- not called from
// outside this file.
export function hasAdjacentHazard(bot, pos) {
  // digDown()'s own lava/water stop only ever looks straight down; a lateral Nether branch risks
  // an open lava sea to the side instead, which that check never sees. The one genuinely new
  // safety piece this stage needs, not duplicated from anywhere else.
  for (const [dx, dy, dz] of [[1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1], [0, 1, 0], [0, -1, 0]]) {
    const block = bot.blockAt(pos.offset(dx, dy, dz));
    if (block && (block.name === "lava" || block.name === "fire")) return true;
  }
  return false;
}

export async function mineAncientDebris(bot, branchLength = 16) {
  /** Branch-mine the Nether's real ancient-debris band (y 8-22), retreating from lava/fire. */
  if (highestPickaxeTier(bot) < 3) {
    log(bot, "mineAncientDebris needs a diamond pickaxe -- ancient debris is immune to anything weaker.");
    return false;
  }
  const y = Math.round(bot.entity.position.y);
  if (y < 8 || y > 22) {
    log(bot, `mineAncientDebris: y=${y} is outside the real 8-22 ancient-debris band -- reposition first.`);
    return false;
  }

  const start = bot.entity.position.clone();
  const dir = branchDirection(bot);
  let collected = 0;
  for (let i = 1; i <= branchLength; i++) {
    if (bot.interrupt_code) break;
    const pos = start.offset(dir.x * i, 0, dir.z * i);
    if (hasAdjacentHazard(bot, pos)) {
      log(bot, `mineAncientDebris: lava or fire next to x:${pos.x.toFixed(1)}, z:${pos.z.toFixed(1)} -- stopping here instead of digging into it.`);
      break;
    }
    await skills.breakBlockAt(bot, pos.x, pos.y, pos.z);
    await skills.breakBlockAt(bot, pos.x, pos.y + 1, pos.z);
    await skills.goToPosition(bot, pos.x, pos.y, pos.z, 0);
    if (world.getNearestBlock(bot, "ancient_debris", 3) && (await skills.collectBlock(bot, "ancient_debris", 1))) collected++;
  }
  log(bot, `mineAncientDebris: branch-mined ${branchLength} blocks, collected ${collected} ancient debris.`);
  return collected > 0;
}
