// Version: 1.1.0
//
// 1.1.0 (2026-11-29, MINECRAFT_BOTS_RESTART_PLAN.md Phase 30): new diagnoseStall() -- the decision
// loop's stall detector (index.js) already catches a command repeating with zero inventory
// change, but Phase 20's own NOTICE text only ever said "try something different," never why.
// Phase 19's exact documented case (craftRecipe("stone_pickaxe", ...) / collectBlocks
// ("cobblestone", ...) forever, no pickaxe ever mined) already has its mechanical tool-gate live
// (skills.js's collectBlock() already calls block.canHarvest() before digging) -- the missing
// piece was purely the decision loop's own corrective text. Deliberately generalized rather than
// stone-specific, using the already-live mc.getItemCraftingRecipes() and the new
// mc.getHarvestTools() (mcdata.js 1.1.0), so the same diagnosis also covers the analogous iron/
// diamond-gate stalls (Phases 31-32) without any stage-specific hardcoding.
//
// 1.0.0 (2026-11-29): new. Closes MINECRAFT_BOTS_RESTART_PLAN.md Phase 4(b)'s never-built
// "task/curriculum" gap. The restart plan originally scoped that to adopting Mindcraft's
// tasks/*.json schema verbatim -- checked directly against kolbytn/mindcraft before writing this,
// that schema (agent_count/initial_inventory/blocked_actions/target/timeout) is an offline
// benchmark-eval format consumed by Python runners, not something a live bot process reads during
// open-ended play. This is a real, own-schema runtime curriculum instead
// (tasks/survival_progression.json), wired into index.js's system prompt as $PROGRESSION.
//
// Deliberately scoped to pickaxe tier only -- the one real Minecraft tech-tree gate (an iron
// pickaxe unlocks diamond ore and obsidian; a diamond pickaxe unlocks ancient debris) -- not a
// revival of the archived priority engine's shelter/food/weapon/fleet-infrastructure ladder. That
// deterministic-ladder approach is exactly what the Mindcraft restart replaced with model
// judgment + a skill library.
//
// Everything here is computed from this bot's own real inventory/equipped slots every call, the
// same "never trust a claim, check real state" rule used everywhere else in this codebase (e.g.
// equipment.js's hasWeapon, world-memory.js's forgetSighting) -- no fleet-wide state, no network
// call, nothing cached across ticks.

import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import * as mc from "./mcdata.js";
import * as world from "./world.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const { stages, complete_message: COMPLETE_MESSAGE } = JSON.parse(
  fs.readFileSync(path.join(__dirname, "tasks", "survival_progression.json"), "utf8"));

// Deliberately NOT the archive's TOOL_TIERS (includes "golden", which doesn't gate mining
// progression and would wrongly count a golden pickaxe as a mid-tier upgrade over wood/stone) and
// NOT equipment.js's MATERIAL_TIER (armor-comparison-shaped -- lumps leather/wood together --
// not pickaxe-progression-shaped). stages[] above is ordered to match this array 1:1.
export const MINING_TIERS = ["wooden", "stone", "iron", "diamond", "netherite"];

const PICKAXE_TIER = new RegExp(`^(${MINING_TIERS.join("|")})_pickaxe$`);

// Armor + offhand slot indices -- same ones equipment.js/the archived mayor.js already use
// (bot.inventory.items() alone excludes worn armor and the offhand slot).
const EQUIPPED_SLOTS = [5, 6, 7, 8, 45];

function allHeldItemNames(bot) {
  const names = bot.inventory.items().map((i) => i.name);
  for (const slot of EQUIPPED_SLOTS) {
    const item = bot.inventory.slots?.[slot];
    if (item) names.push(item.name);
  }
  if (bot.heldItem) names.push(bot.heldItem.name);
  return names;
}

// Returns the index into MINING_TIERS of the best pickaxe this bot actually holds anywhere
// (inventory, equipped slots, or held item), or -1 if she has none at all.
export function highestPickaxeTier(bot) {
  let best = -1;
  for (const name of allHeldItemNames(bot)) {
    const match = PICKAXE_TIER.exec(name);
    if (!match) continue;
    const tier = MINING_TIERS.indexOf(match[1]);
    if (tier > best) best = tier;
  }
  return best;
}

// stages[i] is "the goal for reaching MINING_TIERS[i]" -- so the stage one above whatever tier
// she currently holds is always stages[highestPickaxeTier(bot) + 1].
export function currentStage(bot) {
  const next = stages[highestPickaxeTier(bot) + 1];
  if (!next) return { complete: true, message: COMPLETE_MESSAGE };
  return { complete: false, tier: next.tier, goal: next.goal, hint: next.hint };
}

export function describeProgression(bot) {
  const stage = currentStage(bot);
  if (stage.complete) return `PROGRESSION\n${stage.message}`;
  return `PROGRESSION (survival gear baseline)\nNext milestone: ${stage.goal}\nHint: ${stage.hint}`;
}

// commandName carries its leading "!" exactly as commands.js's parseCommandMessage() returns it;
// args is that same function's positional array (e.g. ["cobblestone", 3] for !collectBlocks).
// Returns a concrete, data-driven correction, or null when nothing specific applies -- callers
// fall back to their own generic text in that case.
export function diagnoseStall(bot, commandName, args = []) {
  if (commandName === "!craftRecipe") {
    const [itemName] = args;
    const recipes = mc.getItemCraftingRecipes(bot, itemName);
    if (!recipes || recipes.length === 0) return null;
    const inventory = world.getInventoryCounts(bot);
    const missing = Object.entries(recipes[0][0])
      .filter(([ingredient, needed]) => (inventory[ingredient] ?? 0) < needed)
      .map(([ingredient]) => ingredient);
    if (missing.length === 0) return null;
    return `You're missing enough ${missing.join(" and ")} to craft ${itemName} -- go get more before trying again.`;
  }
  if (commandName === "!collectBlocks") {
    const [blockName] = args;
    const required = mc.getHarvestTools(bot, blockName);
    if (!required || required.length === 0) return null;
    const held = bot.inventory.items().map((i) => i.name);
    if (required.some((name) => held.includes(name))) return null;
    return `You don't have a tool that can harvest ${blockName} yet -- you need one of: ${required.join(", ")}.`;
  }
  return null;
}
