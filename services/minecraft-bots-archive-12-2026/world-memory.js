// Version: 2.4.0
//
// 2.4.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 34, found rewriting tests/live.test.mjs):
// MEMORY_AGENT is now overridable via MC_MEMORY_AGENT. Real gap found, not previously flagged:
// unlike the old architecture's MC_MEMORY_ROOT (a local file, trivially isolated per test run),
// this file's hermes-memory store is the real fleet's shared, remote instance with MEMORY_AGENT
// hardcoded -- a live test run against the real server had no way to avoid writing test sightings
// into the same namespace the real fleet reads from. The new live-test harness sets
// MC_MEMORY_AGENT to a test-only value before any bot module loads, the same "isolate before
// import" discipline the old file's own header already established for MC_MEMORY_ROOT.
//
// 2.3.0 (2026-11-30, MINECRAFT_BOTS_RESTART_PLAN.md Phase 39): isNotableDiscovery() now also
// treats "pen" as notable, the same kind of special case it already makes for "*_bed" -- a pen is
// a built structure, not a real registered block name, so it could never have qualified via
// NOTABLE_BLOCK_NAMES (that set, by this file's own header, exists specifically to keep an
// incidental block SCAN from becoming a database flood; one deliberate pen-location write is the
// opposite of that problem). This is the only way ranching-skills.js's buildPen()/herdToPen() can
// share a pen's location via recordSightingIfNotable()/findNearby() without a new, parallel
// persistence path next to this file's existing one.
//
// 2.2.0 (2026-11-29): direct instruction, "look in the archive for the chest use/re-use/
// consolidation fixes. examine them and bring them forward" -- ported the content-aware half of
// the archived fleet's known_chests.json (services/minecraft-bots-archive-11-2026/
// action-chests.js 1.2.0): itemFamily()/rankStoreChests()/findConsolidation(), algorithms
// unchanged, re-homed onto this file's own cross-host hermes-memory store instead of the
// archived rag-backend.js-proxied JSON file. recordChestSnapshot()/getKnownChests() write and
// read under a deliberately SEPARATE "chest_contents:" key namespace, not the generic
// "chest:x,y,z" position-only sighting rows recordSightingIfNotable() already writes on every
// incidental block scan -- reusing that namespace would let an unrelated plain findBlocks() call
// silently clobber a real, deliberately-taken contents snapshot with a bare position-only value.
// Not ported (flagged, not silently dropped -- see tests/legacy-baseline/chests.test.mjs's own
// remaining test.todo entries): makeHomeChest()'s deterministic "inventory full, place one"
// behavior (no equivalent automatic-skill-trigger mechanism exists in this architecture's decision
// loop to hang it on), the fleet-wide "chest_built" broadcast, and CHEST_INSPECT_FRESH_MS's
// plain-inspection skip (a performance nicety, not a reuse/consolidation capability).
//
// 2.1.0 (2026-11-29): direct instruction, "fix it. they should use existing tables within a
// reasonable range rather than place a new one or waste resources creating one" -- two gaps found
// evaluating that complaint. (1) A sighting was only ever written, never retracted -- confirmed
// live, 6 crafting_table rows scattered across one play area despite craftRecipe() always
// picking its temporary table back up right after use, so every disposable placement left a
// permanent ghost entry claiming a table still stood there. forgetSighting() now writes a
// tombstone over a removed sighting's own key (never a real DELETE -- hermes-memory has no
// delete route, and adding one means touching and restarting a shared fleet singleton other
// services also depend on; a tombstone value this file's own reader filters out gets the same
// result with far smaller blast radius), and getKnownSightings() now excludes tombstoned rows.
// (2) There was no way for a caller to ask "is one already known nearby" before deciding to place
// a fresh one -- only findClosest() existed (unconditional, no range cutoff; built for the
// "/closest" chat command, not for a skill deciding whether making a new one is even necessary).
// findNearby() adds that cutoff.
//
// 2.0.0 (2026-11-27): direct request, "make the world memory reachable from bots on both
// nodes" -- 1.0.0's local-file design never actually crossed hosts: /mnt/hermes-data is NOT a
// shared mount despite the identical path on every host (confirmed live: separate local LVM
// volumes on dgx-spark and dgx-spark2, different usage, same name by convention only). Rebuilt
// on hermes-memory (tools/hermes-memory.py) instead -- a fleet-wide key/value HTTP service
// already running as a singleton on dgx-spark (MEMORY_URL, default http://10.129.1.15:8102),
// already reachable and authenticated from BOTH hosts, and already wired into every bot process's
// environment (run-bot.sh exports MEMORY_URL/MEMORY_TOKEN for every bot, carried over unused from
// the old architecture -- no new secret, no new service, no new mount). One row per (name,
// position) pair under a single shared "minecraft-world-memory" agent, so a write to one object
// never clobbers another's (unlike 1.0.0's single-blob-per-call-site file, which needed a
// read-modify-write). No local fallback: a failed call is logged and the sighting is simply not
// recorded that one time, the same "fire and forget, never block the caller" contract 1.0.0 had.
//
// Direct request, 2026-11-27 ("verify that all discovered objects get an entry in the world
// memory"): world.getNearestBlocksWhere() -- the one chokepoint every block search in this
// project funnels through -- records every notable result here, fire-and-forget. Entities are
// deliberately NOT recorded: they move, so a remembered position goes stale immediately, unlike a
// chest, a furnace, or an ore vein.

import { FOOD_NAMES } from "./action-vocab.js";

const MEMORY_URL = process.env.MEMORY_URL || "http://10.129.1.15:8102";
const MEMORY_TOKEN = process.env.MEMORY_TOKEN || "";
// Overridable so tests/live.test.mjs can isolate itself into its own namespace -- unlike the old
// architecture's local, MC_MEMORY_ROOT-isolated JSON file, this store is the real fleet's shared,
// remote hermes-memory instance with no per-run isolation otherwise; a live test run against the
// real server would silently write test sightings (chests, furnaces, beds, pens) in among the
// real fleet's own knowledge without this.
const MEMORY_AGENT = process.env.MC_MEMORY_AGENT || "minecraft-world-memory";
const MEMORY_TIMEOUT_MS = 3000;

// "Objects" worth remembering: interactable utility/storage structures, and ore/valuable blocks
// worth mining later. Deliberately excludes plain terrain (stone, dirt, air, ...) -- recording
// every block any broad search (e.g. "!nearbyBlocks", block_types=null) happens to pass over would
// turn this into a full world dump, not a registry of noteworthy finds.
const NOTABLE_BLOCK_NAMES = new Set([
  "chest", "trapped_chest", "ender_chest", "barrel",
  "furnace", "blast_furnace", "smoker",
  "crafting_table", "cartography_table", "fletching_table", "smithing_table",
  "stonecutter", "loom", "grindstone", "brewing_stand", "enchanting_table",
  "anvil", "lectern", "beacon", "respawn_anchor", "bell", "composter",
  "diamond_ore", "deepslate_diamond_ore", "ancient_debris",
  "emerald_ore", "deepslate_emerald_ore",
  "gold_ore", "deepslate_gold_ore",
  "iron_ore", "deepslate_iron_ore",
  "lapis_ore", "deepslate_lapis_ore",
  "redstone_ore", "deepslate_redstone_ore",
  "copper_ore", "deepslate_copper_ore",
  "coal_ore", "deepslate_coal_ore",
  "spawner",
]);
export function isNotableDiscovery(name) {
  return NOTABLE_BLOCK_NAMES.has(name) || name.endsWith("_bed") || name === "pen";
}

function posKey(p) { return `${Math.round(p.x)},${Math.round(p.y)},${Math.round(p.z)}`; }

// Exported for a caller that needs the exact key a chest's own row is filed under -- e.g.
// findConsolidation()'s `involving` option, matching the archive's own exported chestKey().
export function chestKey(position) { return posKey(position); }

async function setState(key, value) {
  const res = await fetch(`${MEMORY_URL}/state`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${MEMORY_TOKEN}` },
    body: JSON.stringify({ agent: MEMORY_AGENT, key, value }),
    signal: AbortSignal.timeout(MEMORY_TIMEOUT_MS),
  });
  if (!res.ok) throw new Error(`hermes-memory POST /state -> ${res.status}`);
}

async function listState() {
  const res = await fetch(`${MEMORY_URL}/state/${MEMORY_AGENT}`, {
    headers: { Authorization: `Bearer ${MEMORY_TOKEN}` },
    signal: AbortSignal.timeout(MEMORY_TIMEOUT_MS),
  });
  if (!res.ok) throw new Error(`hermes-memory GET /state/${MEMORY_AGENT} -> ${res.status}`);
  const body = await res.json();
  return body.state || [];
}

// Fire-and-forget by every caller: getNearestBlocksWhere() is synchronous (mineflayer-pathfinder
// and the whole skill library depend on that), so recording a sighting can never block into, or
// throw out of, the caller's own control flow.
export async function recordSightingIfNotable(name, position) {
  if (!isNotableDiscovery(name)) return;
  try {
    await setState(`${name}:${posKey(position)}`, {
      x: position.x, y: position.y, z: position.z, lastSeenAt: new Date().toISOString(),
    });
  } catch (err) {
    console.error("world-memory: failed to record a sighting:", err.message);
  }
}

// A removed sighting is recorded here, not deleted -- hermes-memory has no delete route, and
// every reader below filters a tombstoned row out exactly as if it had never existed.
export async function forgetSighting(name, position) {
  if (!isNotableDiscovery(name)) return;
  try {
    await setState(`${name}:${posKey(position)}`, { removed: true, removedAt: new Date().toISOString() });
  } catch (err) {
    console.error("world-memory: failed to forget a sighting:", err.message);
  }
}

export async function getKnownSightings(name) {
  try {
    const rows = await listState();
    return rows.filter((r) => r.key.startsWith(`${name}:`) && !r.value.removed).map((r) => r.value);
  } catch (err) {
    console.error("world-memory: failed to read known sightings:", err.message);
    return [];
  }
}

// For the "/closest <item>" chat command: the nearest known sighting of `name` to `fromPosition`,
// with its own distance attached, or null if nothing is known yet.
export async function findClosest(name, fromPosition) {
  const sightings = await getKnownSightings(name);
  let best = null;
  let bestDistance = Infinity;
  for (const s of sightings) {
    const distance = Math.hypot(s.x - fromPosition.x, s.y - fromPosition.y, s.z - fromPosition.z);
    if (distance < bestDistance) {
      bestDistance = distance;
      best = s;
    }
  }
  return best ? { ...best, distance: bestDistance } : null;
}

// For a skill deciding whether making a new `name` is even necessary: the nearest known sighting
// within `maxDistance`, or null if the closest one known is further than that (or nothing is
// known at all) -- a caller should not be sent chasing a distant, possibly-stale sighting just
// because it happens to be the closest one that exists anywhere.
export async function findNearby(name, fromPosition, maxDistance) {
  const closest = await findClosest(name, fromPosition);
  if (!closest || closest.distance > maxDistance) return null;
  return closest;
}

// ---- Chest contents memory (ported from the archive's known_chests.json) --------------------
//
// Direct request, 2026-09-13 originally ("remember what is in chests when someone opens it. if
// someone takes the item out of a chest, redact it from global memory"), ported forward
// 2026-11-29. Deliberately NOT the position-only sighting rows above: a chest's contents change
// every time anyone opens it, so this needs a real point-in-time overwrite on every real
// interaction, not a growing pile of similar notes. Recording a FULL snapshot each time means
// "redaction" (an item someone took out) is just a side effect of writing the current truth,
// never a separate delete-this-one-item operation that could drift from reality.

// Called after every real chest interaction (a plain open, open+withdraw, or open+deposit) with
// whatever the open container's containerItems() shows at that exact moment. slotCount (the
// container window's inventoryStart) lets a caller skip a chest already known to be full.
export async function recordChestSnapshot(position, items, slotCount) {
  const contents = {};
  for (const item of items) contents[item.name] = (contents[item.name] || 0) + item.count;
  try {
    await setState(`chest_contents:${posKey(position)}`, {
      x: position.x, y: position.y, z: position.z,
      contents,
      ...(slotCount ? { freeSlots: Math.max(0, slotCount - items.length) } : {}),
      lastSeenAt: new Date().toISOString(),
    });
  } catch (err) {
    console.error("world-memory: failed to record a chest snapshot:", err.message);
  }
}

export async function getKnownChests() {
  try {
    const rows = await listState();
    return rows.filter((r) => r.key.startsWith("chest_contents:")).map((r) => r.value);
  } catch (err) {
    console.error("world-memory: failed to read known chests:", err.message);
    return [];
  }
}

// Direct request, 2026-11-07 originally: "check world knowledge of chest contents before
// stashing inventory in a chest, and stash their items in a chest already containing the same or
// similar items... Similar means one family: any wood's logs, any color's wool, every seed, all
// the stone kinds, all food, tools, armor."
const STONE_ITEM_NAMES = new Set(["cobblestone", "stone", "cobbled_deepslate", "deepslate", "granite",
  "diorite", "andesite", "tuff", "blackstone", "netherrack", "sandstone"]);
const FAMILY_SUFFIX = /_(log|wood|stem|planks|sapling|leaves|wool|carpet|bed|seeds|ingot|nugget|ore|dye|boat)$/;
export function itemFamily(name) {
  if (name.startsWith("raw_")) return "ore";
  if (STONE_ITEM_NAMES.has(name)) return "stone";
  if (FOOD_NAMES.includes(name)) return "food";
  if (/_(sword|pickaxe|axe|shovel|hoe)$/.test(name)) return "tools";
  if (/_(helmet|chestplate|leggings|boots)$/.test(name)) return "armor";
  const suffix = name.match(FAMILY_SUFFIX)?.[1];
  if (suffix === "wood" || suffix === "stem") return "log";
  return suffix ?? name;
}

export const STORE_CANDIDATE_LIMIT = 5;

// Where to put itemName: chests already holding it first, then ones holding its family, then
// empty or never-snapshotted ones, then the rest; a chest last seen full goes behind all of
// those. Nearest first within each tier. `livePositions` are chests a local search just saw;
// known chests within maxDistance of `point` join them even when the local search missed them
// (chunk not loaded, out of this bot's own render distance, found by a different bot, ...).
export function rankStoreChests(knownChests, livePositions, itemName, point, maxDistance) {
  const family = itemFamily(itemName);
  const knownByKey = new Map(knownChests.map((k) => [posKey(k), k]));
  const candidates = new Map();
  for (const pos of livePositions) {
    const key = posKey(pos);
    candidates.set(key, { position: { x: pos.x, y: pos.y, z: pos.z }, known: knownByKey.get(key) });
  }
  for (const known of knownChests) {
    const key = posKey(known);
    if (candidates.has(key)) continue;
    const dist = Math.hypot(known.x - point.x, known.y - point.y, known.z - point.z);
    if (dist > maxDistance) continue;
    candidates.set(key, { position: { x: known.x, y: known.y, z: known.z }, known });
  }
  const tier = ({ known }) => {
    const names = Object.keys(known?.contents ?? {});
    const base = names.includes(itemName) ? 0
      : names.some((n) => itemFamily(n) === family) ? 1
      : names.length === 0 ? 2 : 3;
    return known?.freeSlots === 0 ? base + 4 : base;
  };
  return [...candidates.values()]
    .map((c) => ({ ...c, tier: tier(c), dist: Math.hypot(c.position.x - point.x, c.position.y - point.y, c.position.z - point.z) }))
    .sort((a, b) => a.tier - b.tier || a.dist - b.dist);
}

// One family's items split between two known chests within maxDistance of `point`: the move is
// from the chest holding less of it into the one holding more. `involving` limits it to splits
// that include that one chest's own key (posKey(position)) -- for reacting to the chest just
// looked into, rather than re-scanning everything known. Null when nothing nearby is split.
export function findConsolidation(knownChests, point, maxDistance, { involving } = {}) {
  const byFamily = new Map();
  for (const known of knownChests) {
    const dist = Math.hypot(known.x - point.x, known.y - point.y, known.z - point.z);
    if (dist > maxDistance) continue;
    const key = posKey(known);
    for (const [name, count] of Object.entries(known.contents ?? {})) {
      const family = itemFamily(name);
      if (!byFamily.has(family)) byFamily.set(family, new Map());
      const chests = byFamily.get(family);
      if (!chests.has(key)) {
        chests.set(key, { key, position: { x: known.x, y: known.y, z: known.z }, freeSlots: known.freeSlots, total: 0, items: {} });
      }
      const holding = chests.get(key);
      holding.total += count;
      holding.items[name] = count;
    }
  }
  let best = null;
  for (const [family, chests] of byFamily) {
    if (chests.size < 2) continue;
    if (involving && !chests.has(involving)) continue;
    const ordered = [...chests.values()].sort((a, b) => b.total - a.total);
    const to = ordered[0];
    const from = ordered[ordered.length - 1];
    // A full chest takes nothing; what she carried would go straight back where it came from.
    if (to.freeSlots === 0) continue;
    if (!best || from.total > best.from.total) best = { family, from, to };
  }
  return best;
}
