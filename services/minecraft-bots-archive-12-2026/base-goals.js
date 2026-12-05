// Version: 1.0.0
//
// 1.0.0 (2026-12-04, MINECRAFT_BOTS_RESTART_PLAN.md Phase 57): new. Closes the shelter-building
// investigation's root cause (direct operator question "why are they not building shelters?"):
// zero !buildShelter calls from either bot since the 2026-12-03 reinit, even though the command
// is fully built and documented (Phase 38). Root cause was a prompt-priority gap, not a missing
// capability -- Amy's own core_directive names a crafting table, a furnace, a chest, a bed for
// every bot, then real shelter, all in one unranked free-text sentence with no tracking of
// whether items 1-4 were even done, so the buried 5th item never competed against
// curriculum.js's own concrete, structured pickaxe-tier nudge, which won every time.
//
// Deliberately role-GATED, not universal: only renders for a persona whose own profile.json
// defines `base_goals` (currently Amy only) -- this is NOT a revival of the archived priority
// engine's fleet-wide shelter/food/weapon ladder that curriculum.js's own header already
// disclaims reviving. It surfaces a bot's own already-stated directive as tracked, ordered
// status (same shape as $PROGRESSION), computed from real world state every call, the same
// "never trust a claim, check real state" rule used everywhere else in this codebase
// (world-memory.js's forgetSighting, equipment.js's hasWeapon). The model still decides
// order/timing/urgency against everything else in the prompt; this only removes the
// "no tracking" half of the root cause, the same way curriculum.js's diagnoseStall() only
// replaced a generic "try something different" with a concrete reason.
//
// Anchored on bot.spawnPoint (the same "home" index.js already pins and refreshLivingSpace()
// already uses), at shelter.js's own BED_SEARCH_DISTANCE -- the scale that module already
// treats as "the shared base," reused here rather than inventing a second radius constant for
// the same thing.

import { BOT_ROLES } from "./roles.js";
import * as shelter from "./shelter.js";

const HOME_RADIUS = shelter.BED_SEARCH_DISTANCE;

function homeOf(bot) {
  return bot.spawnPoint ?? bot.entity?.position ?? null;
}

function blockNearHome(bot, home, name) {
  if (!home) return false;
  const found = bot.findBlocks({
    point: home,
    matching: (block) => block?.name === name,
    maxDistance: HOME_RADIUS,
    count: 1,
  });
  return !!(found && found.length);
}

// Beds are colour-qualified (*_bed) and two blocks each (head + foot) -- dedupe by the head
// position shelter.js's own bedHalves() already derives, rather than counting raw block hits.
function bedCountNearHome(bot, home) {
  if (!home) return 0;
  const positions = bot.findBlocks({
    point: home,
    matching: (block) => shelter.isBedName(block?.name),
    maxDistance: HOME_RADIUS,
    count: 256,
  }) || [];
  const heads = new Set();
  for (const pos of positions) {
    const block = bot.blockAt(pos);
    if (block) heads.add(shelter.posKey(shelter.bedHalves(block)[0]));
  }
  return heads.size;
}

const CHECKS = {
  crafting_table: (bot, home) => blockNearHome(bot, home, "crafting_table"),
  furnace: (bot, home) => blockNearHome(bot, home, "furnace"),
  chest: (bot, home) => blockNearHome(bot, home, "chest") || blockNearHome(bot, home, "trapped_chest"),
  shelter: (bot, home) => shelter.shelterRoomsNear(bot, home).length > 0,
};

// goals is persona.base_goals from profile.json -- undefined/empty for any bot that doesn't
// define one, in which case this renders nothing (role-gated, see header). Each goal is
// { id, label, check }, where check is one of the CHECKS keys above or "beds" (handled
// separately below since it needs the fleet size, not just this bot's own state).
export function describeBaseGoals(bot, goals) {
  if (!goals || !goals.length) return "";
  const home = homeOf(bot);
  const fleetSize = Object.keys(BOT_ROLES).length;
  const bedsFound = bedCountNearHome(bot, home);
  const statuses = goals.map((goal) => {
    if (goal.check === "beds") {
      return { goal, done: bedsFound >= fleetSize, extra: ` (${bedsFound}/${fleetSize} found nearby)` };
    }
    const check = CHECKS[goal.check];
    return { goal, done: check ? check(bot, home) : false, extra: "" };
  });
  const lines = statuses.map(({ goal, done, extra }) => `${done ? "[x]" : "[ ]"} ${goal.label}${extra}`);
  const next = statuses.find((status) => !status.done);
  const nextLine = next
    ? `\nNext: ${next.goal.label}`
    : "\nAll done -- everything on this list is built.";
  return `BASE INFRASTRUCTURE (your own directive, tracked)\n${lines.join("\n")}${nextLine}`;
}
