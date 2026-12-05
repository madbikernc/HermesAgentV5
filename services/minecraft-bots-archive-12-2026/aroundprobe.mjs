// Version: 1.0.0
//
// Standalone, raw-mineflayer diagnostic probe -- connects a plugin-free spectator bot (MBProbe),
// teleports above the given coordinate, and prints an ASCII map of the surrounding blocks across
// 4 Y-levels. Built live, 2026-11-28 (MINECRAFT_BOTS_RESTART_PLAN.md Phase 24), to root-cause a
// lateral tree-wedge pathfinding freeze by reproducing the exact block geometry a bot was stuck
// against; reused directly, 2026-11-30 (Phase 44), to confirm a "buried" test block really has
// zero exposed faces before fixing collectBlock()'s candidate selection. Kept as a general-purpose
// tool rather than one-off scratch -- any "why did the bot get stuck/fail to path/fail to reach
// this block" investigation benefits from seeing the real terrain instead of guessing from logs.
//
// Usage: node aroundprobe.mjs <x> <y> <z>  (run from services/minecraft-bots/ against the live or
// test-arena bot-sandbox server; connects as a separate, harmless spectator bot and exits itself).

import mineflayer from "mineflayer";
import { Vec3 } from "vec3";
import { execFileSync } from "node:child_process";
const rcon = (...c) => execFileSync("python3", ["tests/live/rcon.py", ...c], { encoding: "utf8" });
const [cx, cy, cz] = process.argv.slice(2).map(Number);
const bot = mineflayer.createBot({ host: "192.168.1.221", port: 25580, username: "MBProbe", auth: "offline" });
bot.once("spawn", async () => {
  rcon("gamemode spectator MBProbe", `tp MBProbe ${cx} ${cy + 12} ${cz}`);
  await new Promise((r) => setTimeout(r, 7000));
  const abbr = (n) => n === "air" ? "." : n === "short_grass" || n === "tall_grass" ? "," : n.endsWith("_door") ? "D" : n.endsWith("_bed") ? "B" : n.endsWith("planks") ? "P" : n === "cobblestone" ? "C" : n === "dirt" || n === "grass_block" ? "d" : n.endsWith("fence") ? "F" : n.endsWith("fence_gate") ? "G" : n === "chest" ? "H" : n === "furnace" ? "U" : n === "crafting_table" ? "T" : n === "torch" || n === "wall_torch" ? "i" : n === "farmland" ? "f" : n === "wheat" ? "w" : n.endsWith("log") ? "L" : n === "stone" ? "S" : "?" ;
  const other = new Set();
  for (let y = cy - 1; y <= cy + 2; y++) {
    console.log(`y=${y}   x ${cx - 12}..${cx + 12} -> , rows z ${cz - 10}..${cz + 10}`);
    for (let z = cz - 10; z <= cz + 10; z++) {
      let row = "";
      for (let x = cx - 12; x <= cx + 12; x++) {
        const n = bot.blockAt(new Vec3(x, y, z))?.name ?? "?";
        const a = abbr(n); if (a === "?") other.add(n);
        row += (x === cx && z === cz) ? "@" : a;
      }
      console.log(`${String(z).padStart(5)} ${row}`);
    }
  }
  console.log("other:", [...other].join(" "));
  process.exit(0);
});
