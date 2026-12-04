// Version: 1.18.1
//
// Behavior baseline for the Minecraft bots: measures what the bots on THIS host actually did over
// a recent window (from their systemd journals) and compares it against the committed baseline in
// tests/baselines/<host>.json. A metric that moved in its "worse" direction by more than its
// tolerance is a regression and fails the run.
//
//   node tests/baseline.mjs                 compare the last 24h against the baseline
//   node tests/baseline.mjs --hours 6       ...a different window
//   node tests/baseline.mjs --update        record the current window AS the new baseline
//   node tests/baseline.mjs --save <file>   also write this run's measurements to <file>
//   node tests/baseline.mjs --log <file>    read log lines from a file instead of journalctl
//
// Rates are per bot-day (or ratios), so a baseline survives a different window length or bot count.
// When a behavior fix lands, add the metric that proves it here (see tests/README.md), and after
// the fix has run live for a day, --update and commit the new baseline deliberately.
//
// Revision History: 1.18.1 | 2026-12-02 | measure()'s own bot-name regex only matched plain
//   lowercase letters ([A-Z][a-z]+), so every real bot's own "[Name_Role] " log prefix
//   (Amy_Builder, Babs_Miner -- the 2026-11-26 rename) matched zero bots ("(none seen)"),
//   silently floor-dividing every per-bot-day metric by 1 instead of the real bot count (2x
//   overstated) via perBotDay()'s Math.max(1, ctx.bots). Widened to allow underscores/digits,
//   same fix tests/monitoring.mjs 1.0.1 needed for the identical reason. Found investigating
//   minecraft-bots-tests-baseline.service's "1 metric(s) regressed" -- the committed baseline
//   itself turned out to be the real problem (recorded 2026-09-24 against a 5-bot fleet and the
//   pre-rewrite architecture, never updated since; almost every metric reads "n/a" now), but
//   this bug had to be fixed first or a re-recorded baseline would have been wrong the same way.
// 1.17.0 | 2026-11-14 | stuck_shelter_builds_per_bot_day.
// 1.16.0 | 2026-11-11 | gohome_no_path_per_bot_day, climb_legs_per_bot_day.
// 1.15.0 | 2026-11-11 | noop_shelter_builds_per_bot_day.
// 1.14.0 | 2026-11-07 | no_path_action_failures_per_bot_day, stepped_goto_legs_per_bot_day.
// 1.13.0 | 2026-11-07 | stores_with_own_kind_per_bot_day, chest_consolidations_per_bot_day.
// 1.12.0 | 2026-11-06 | shore_no_path_per_bot_day.
// 1.11.0 | 2026-11-05 | residence_chest_refusals_per_bot_day, fence_craft_failures_per_bot_day.
// 1.10.0 | 2026-11-04 | full_inventory_dig_failures_per_bot_day,
//   missing_tool_failures_per_bot_day, mine_no_path_per_bot_day, utility_done_rejections_per_bot_day,
//   shelter_capacity_noop_completions_per_bot_day (the 24h-review loops); drowning_emergencies_per_bot_day,
//   store_destination_full_per_bot_day, trash_burned_per_bot_day.
// 1.9.0 | 2026-11-02 | access_clears_per_bot_day (patch_shelter vs clear_access).
// 1.8.0 | 2026-11-01 | farms_planted_per_bot_day (stand-in Farmer/Herder).
// 1.7.0 | 2026-11-01 | failed_food_steps_per_bot_day (hunt range/chickens, food-goal retry wait).
// 1.6.0 | 2026-10-30 | bed_placements_per_bot_day, absent_give_attempts_per_bot_day
//   hunts_that_fed_per_bot_day and farm_supply_failures_per_bot_day (wrong-way shelter door,
//   bus-history replay, hunting when starving, the food goal no longer run as a farm).
// 1.5.0 | 2026-10-27 | smelt_successes_per_bot_day and
//   shelter_site_failures_per_bot_day (Builder-checklist usability fix + shelter search radius fix).
// 1.4.0 | 2026-10-22 | unreachable_target_bailouts_per_bot_day (actions.js
//   1.92.0's noPath burst bailout for the attack action).
// 1.0.0 | 2026-09-24 | Initial metrics from the 2026-09-23 fleet measurement.
// 1.1.0 | 2026-09-24 | action_failure_rate (OUTCOME lines) and routine_skips_per_bot_day (ROUTINE_SKIPS).
// 1.2.0 | 2026-09-25 | failed_eats_per_bot_day and farm_ranch_successes_per_bot_day (farming/ranching fixes).
// 1.3.0 | 2026-10-07 | access_obstructions_per_bot_day, dig_error_bursts_per_bot_day,
//   living_spaces_recognised and torch_trail_placements_per_bot_day (access/shelters/tunnelling torches).
// 1.3.1 | 2026-10-08 | living_spaces_recognised tracks the log label fix: "anchor(s)", not "bed(s)".
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import os from "node:os";
import { fileURLToPath } from "node:url";

const args = process.argv.slice(2);
const flag = (name) => args.includes(name);
const option = (name, fallback) => (args.includes(name) ? args[args.indexOf(name) + 1] : fallback);
const HOURS = Number(option("--hours", "24"));
const HOST = option("--host", os.hostname());
const BASELINE_DIR = fileURLToPath(new URL("./baselines/", import.meta.url));
const BASELINE_FILE = `${BASELINE_DIR}${HOST}.json`;

// ---- log source ------------------------------------------------------------------------------
function readLines() {
  const file = option("--log", null);
  const text = file
    ? readFileSync(file, "utf8")
    : execFileSync("journalctl", ["-u", "minecraft-bot-*.service", "--since", `-${HOURS}h`, "-o", "cat", "--no-pager"],
        { encoding: "utf8", maxBuffer: 1024 * 1024 * 1024 });
  return text.split("\n");
}

// ---- metrics -----------------------------------------------------------------------------------
// Each metric: count(s) of regexes over the window, turned into a value. `better` says which
// direction is an improvement; `tolerance` is the allowed relative move the other way (plus
// `floor`, an absolute slack so near-zero metrics don't flap).
const perBotDay = (n, ctx) => n / Math.max(1, ctx.bots) / (ctx.hours / 24);
const ratio = (a, b) => (a + b ? a / (a + b) : null);

// One line per finished home-lighting attempt: gave up for lack of torches, a failed torch craft,
// or the final light_area outcome (intermediate "grabbed/crafted torches" lines aren't counted).
const LIGHTING_ATTEMPT = /home lighting: (no torches|crafted torches first -- .*\(ok=false|(?!crafted|grabbed|no torches).*\(ok=)/;

const METRICS = {
  deaths_per_bot_day: {
    about: "deaths ('died at ...') per bot per day",
    better: "lower", tolerance: 0.25, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] died at /), ctx),
  },
  attack_win_rate: {
    about: "share of finished fights that ended in a real kill (MB-01)",
    better: "higher", tolerance: 0.15, floor: 0.05,
    value: (c) => ratio(c(/(attack|squad response result|self-defense result): took care of it/),
      c(/gave up on the fight|lost track of it/)),
  },
  // 2026-10-22: a target sensed within SELF_DEFENSE_RANGE but genuinely unpathable (actions.js
  // 1.92.0's noPath burst bailout) is deliberately NOT counted as an attack_win_rate loss -- it
  // was never a fight with any chance of a hit, the same reasoning that already excludes "broke
  // off the fight" (preemption). This metric is where that case stays visible instead of just
  // vanishing from the ratio -- investigated live after a real regression (0.846 baseline ->
  // 0.099 measured) traced mostly to Luke/Mark holding 90s doomed fights against unreachable
  // targets near the 2026-10-08 fresh-world terrain.
  unreachable_target_bailouts_per_bot_day: {
    about: "attack bailed early because the target was sensed but genuinely unpathable, not fought at all",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/couldn't reach it -- no path through\./), ctx),
  },
  planner_action_ratio: {
    about: "goal steps actually executed per planner call (efficiency pass)",
    better: "higher", tolerance: 0.25, floor: 0.05,
    value: (c) => { const plans = c(/\] goal plan:/); return plans ? c(/\] goal step: /) / plans : null; },
  },
  planner_calls_per_bot_day: {
    about: "goal-planner model calls per bot per day",
    better: "lower", tolerance: 0.3, floor: 20,
    value: (c, ctx) => perBotDay(c(/\] goal plan:/), ctx),
  },
  guard_goals_per_bot_day: {
    about: "Soldier guard goals started per bot per day (guard churn)",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/Soldier priority goal \(guard\)/), ctx),
  },
  home_lighting_attempts_per_bot_day: {
    about: "home-lighting attempts per bot per day",
    better: "lower", tolerance: 0.5, floor: 10,
    value: (c, ctx) => perBotDay(c(LIGHTING_ATTEMPT), ctx),
  },
  home_lighting_success_rate: {
    about: "home-lighting attempts that lit something",
    better: "higher", tolerance: 0.3, floor: 0.05,
    value: (c) => { const all = c(LIGHTING_ATTEMPT); return all ? c(/home lighting: (lit up|area's already lit)/) / all : null; },
  },
  store_failure_rate: {
    about: "surplus-store trips that found no usable chest",
    better: "lower", tolerance: 0.25, floor: 0.05,
    value: (c) => ratio(c(/(inventory management|inventory insurance|post-craft cleanup): found chests nearby, but/),
      c(/(inventory management|inventory insurance|post-craft cleanup): stored /)),
  },
  dropped_messages_per_bot_day: {
    about: "incoming messages dropped unanswered (MB-06)",
    better: "lower", tolerance: 0.5, floor: 3,
    value: (c, ctx) => perBotDay(c(/busy, dropping|incoming queue full, dropping|queued message expired/), ctx),
  },
  stuck_teleports_per_bot_day: {
    about: "stuck-rescue teleports (MB-03/MB-22)",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] TELEPORT: /), ctx),
  },
  rejected_done_per_bot_day: {
    about: "completion claims that failed validation",
    better: "lower", tolerance: 0.5, floor: 3,
    value: (c, ctx) => perBotDay(c(/REJECTED DONE|SUSPICIOUS DONE/), ctx),
  },
  action_failure_rate: {
    about: "actions that genuinely failed (not interrupted, not refused), from OUTCOME lines (MB-18)",
    better: "lower", tolerance: 0.25, floor: 0.05,
    value: (c) => {
      const all = c(/\] OUTCOME \{/);
      return all ? c(/\] OUTCOME \{.*"ok":false,"cancelled":false,"refused":false/) / all : null;
    },
  },
  routine_skips_per_bot_day: {
    about: "periodic checks that lost their turn to other work (fairness), from ROUTINE_SKIPS lines",
    better: "lower", tolerance: 0.5, floor: 50,
    value: (c, ctx) => { const n = c.sumJson(/\] ROUTINE_SKIPS (\{.*\})/); return n ? perBotDay(n, ctx) : null; },
  },
  failed_eats_per_bot_day: {
    about: "\"eat\" with nothing to eat -- 4,203/day on spark before hunger fetched food (2026-09-25)",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/\] OUTCOME \{"type":"eat","ok":false,"cancelled":false/), ctx),
  },
  farm_ranch_successes_per_bot_day: {
    about: "harvest/build_pen/herd_to_pen/breed that succeeded -- 0/day before farm goals ran directly (2026-09-25)",
    better: "higher", tolerance: 0.5, floor: 0.2,
    value: (c, ctx) => perBotDay(c(/\] OUTCOME \{"type":"(harvest|build_pen|herd_to_pen|breed)","ok":true/), ctx),
  },
  crashes_per_bot_day: {
    about: "JS runtime errors and OOMs",
    better: "lower", tolerance: 0.5, floor: 0.5,
    value: (c, ctx) => perBotDay(c(/TypeError|ReferenceError|is not a function|heap out of memory/), ctx),
  },
  // 2026-10-07 (access, shelters, tunnelling torches). Two numbers the new rules should push down,
  // and two that prove the recognition and the trail are running at all -- a fix that silently
  // does nothing is the failure mode these are here to catch (the home-lighting gate went quiet
  // for days, twice, before any metric would have shown it).
  access_obstructions_per_bot_day: {
    about: "blocks cleared from in front of a chest/bed/door -- should fall as placements stop creating them",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] cleared a .* blocking the /), ctx),
  },
  dig_error_bursts_per_bot_day: {
    about: "4+ dig_error resets in 3s, forcing walk-only pathing (§42/§48) -- a route the search kept "
      + "retrying into a dig that never completes, usually at the crowded base; shell protection "
      + "should take the wall routes out of the search entirely",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/dig_error burst -- forcing walk-only pathing/), ctx),
  },
  living_spaces_recognised: {
    about: "share of living-space scans that found a real shelter round a bed (0 means the recognition is dead)",
    better: "higher", tolerance: 0.3, floor: 0.05,
    value: (c) => {
      const scans = c(/\] living space: /);
      return scans ? c(/\] living space: \d+ anchor\(s\), [1-9]\d* interior cell/) / scans : null;
    },
  },
  torch_trail_placements_per_bot_day: {
    about: "torches hung while digging -- 0/day before the trail existed (2026-10-07)",
    better: "higher", tolerance: 0.5, floor: 0.5,
    value: (c, ctx) => perBotDay(c(/\] torch trail: lit /), ctx),
  },
  // 2026-10-27: Builder-checklist false-"done" fix (chest/furnace/crafting_table now go through
  // real-interaction usability, not bare existence) and the shelter site-search radius fix
  // (findShelterSite now rings outward past the old fixed 4-block core). smelt_successes was 0/day
  // fleet-wide in a prior incident (2026-09-21) from the same "furnace marked usable forever"
  // mechanism this fix targets; shelter_site_failures is the exact log line a crowded base emits
  // once individual-shelter site-finding runs out of room within the old radius.
  smelt_successes_per_bot_day: {
    about: "smelt actions that actually produced output -- 0/day fleet-wide during the 2026-09-21 furnace incident",
    better: "higher", tolerance: 0.5, floor: 0.2,
    value: (c, ctx) => perBotDay(c(/\] OUTCOME \{"type":"smelt","ok":true/), ctx),
  },
  shelter_site_failures_per_bot_day: {
    about: "findShelterSite() found nowhere to put a new individual shelter within its search radius",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/couldn't find a flat, clear 3x3 spot within 48 blocks of home\./), ctx),
  },
  // 2026-10-30: a shelter door facing the wrong way kept Babs out of her own room (every bed
  // placement timed out), replayed bus history had her answering offline bots' item requests, and
  // starving with empty chests she had nothing left to try.
  bed_placements_per_bot_day: {
    about: "beds actually placed -- Babs placed none in a day behind a wrong-way shelter door",
    better: "higher", tolerance: 0.5, floor: 0.2,
    value: (c, ctx) => perBotDay(c(/\] OUTCOME \{"type":"place_bed","ok":true/), ctx),
  },
  absent_give_attempts_per_bot_day: {
    about: "gives to a bot not in sight -- mostly stale requests replayed from the bus after a restart",
    better: "lower", tolerance: 0.5, floor: 2,
    value: (c, ctx) => perBotDay(c(/\] give result: I can't see \w+ nearby\./), ctx),
  },
  hunts_that_fed_per_bot_day: {
    about: "hunts that brought back food -- 0/day before starving bots could hunt (2026-10-30)",
    better: "higher", tolerance: 0.5, floor: 0.2,
    value: (c, ctx) => perBotDay(c(/\] OUTCOME \{"type":"hunt","ok":true/), ctx),
  },
  farm_supply_failures_per_bot_day: {
    about: "farm goals that couldn't get their hoe/seeds -- Babs ran ~90/hour when her food goal was routed as a farm (2026-10-30)",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/\] farm goal: needed \w+ -- .*\(ok=false\)/), ctx),
  },
  failed_food_steps_per_bot_day: {
    about: "food-goal steps that found nothing -- ~12,000/bot-day on 2026-11-01 with no prey in 32 blocks, retried every 2s",
    better: "lower", tolerance: 0.5, floor: 50,
    value: (c, ctx) => perBotDay(c(/\] food goal: .*\(ok=false\)/), ctx),
  },
  farms_planted_per_bot_day: {
    about: "farm plots started -- 0 on 2026-11-01 with Bob (Farmer) offline and nobody standing in",
    better: "higher", tolerance: 0.5, floor: 0.2,
    value: (c, ctx) => perBotDay(c(/\] farm goal: started a farm plot/), ctx),
  },
  access_clears_per_bot_day: {
    about: "blocks dug out of a door/bed/chest's way -- ~176/bot-day on 2026-11-01, patch_shelter refilling a doorway that clear_access then cleared",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/\] access check: cleared \d+ block/), ctx),
  },
  full_inventory_dig_failures_per_bot_day: {
    about: "digs that failed because every slot was full (collectBlock's \"no defined chest locations\") -- ~170/bot-day on 2026-11-03",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/OUTCOME .*There are no defined chest locations!/), ctx),
  },
  missing_tool_failures_per_bot_day: {
    about: "mine steps refused for want of a pickaxe -- ~470/bot-day on 2026-11-03, Babs with none running the stone upgrade",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/OUTCOME \{"type":"mine","ok":false.*need a better tool for/), ctx),
  },
  mine_no_path_per_bot_day: {
    about: "mine steps that failed \"No path\" -- ~440/bot-day on 2026-11-03, the nearest stone buried",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/OUTCOME \{"type":"mine","ok":false.*No path to the goal/), ctx),
  },
  utility_done_rejections_per_bot_day: {
    about: "planner DONE claims rejected for a crafting table/furnace/chest not at home -- ~180/bot-day on 2026-11-03",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/REJECTED DONE \(claimed (crafting_table|furnace|chest) done/), ctx),
  },
  shelter_capacity_noop_completions_per_bot_day: {
    about: "shelter_capacity goals \"completed\" by a bot that already had her shelter -- ~100/bot-day on 2026-11-03",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/goal complete \(built a shelter with a bed in it\): go home and build yourself/), ctx),
  },
  // 2026-11-05: two loops that kept the Herder from ever building a pen, and every bot's lower work
  // behind a chest that couldn't go in. Both belong at ~0.
  residence_chest_refusals_per_bot_day: {
    about: "residence chest refused for cutting off a bed or door -- ~1,500/bot in a few hours on 2026-11-05 (two-bed shelter)",
    better: "lower", tolerance: 0.5, floor: 2,
    value: (c, ctx) => perBotDay(c(/\] shelter goal: a chest at .* would block/), ctx),
  },
  // 2026-11-11: the fleet's one finished residence was handed back as a shelter site every tick, and
  // "build" on it did nothing and passed as progress (home-scan.js 1.0.1, index.js 2.144.1).
  noop_shelter_builds_per_bot_day: {
    about: "shelter goal steps where \"build\" did nothing and passed as ok -- 646-3,309/bot in the 24h to 2026-11-11",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/\] shelter goal: the shelter is already standing\. \(ok=true\)/), ctx),
  },
  // 2026-11-14 (home-scan.js 1.1.0): a shell whose every missing block would cut off a fixture can
  // never be finished, but every shelter goal was handed it back.
  stuck_shelter_builds_per_bot_day: {
    about: "\"build\" placed nothing because every missing block was left open for a fixture -- 439 fleet-wide in the 13h to 2026-11-14",
    better: "lower", tolerance: 0.5, floor: 2,
    value: (c, ctx) => perBotDay(c(/\] shelter goal: built part of a shelter: 0 placed, \d+ still missing \(\d+ left open/), ctx),
  },
  // 2026-11-11 (swim-movements.js 1.7.0): a step up through rock was priced past the pathfinder's
  // per-move limit, so a bot that went down into a cave could not come back up (Amy, y=3, an hour).
  gohome_no_path_per_bot_day: {
    about: "\"gohome\" failed No path -- 115 fleet-wide in the 48h to 2026-11-11, Amy's from a cave 90 blocks down",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] OUTCOME \{"type":"gohome","ok":false[^}]*No path/), ctx),
  },
  climb_legs_per_bot_day: {
    about: "stepped-goto climbs out from under rock toward a goal 10+ blocks up (0 before 2026-11-11: none could happen)",
    better: "higher", tolerance: 0.5, floor: 0.2,
    value: (c, ctx) => perBotDay(c(/\] pathfinder: the goal is \d+ blocks up, under rock/), ctx),
  },
  fence_craft_failures_per_bot_day: {
    about: "\"craft <wood>_fence\" failed -- 20+/bot-day for Dale and Bob on 2026-11-04 (sticks made for one run, not eight)",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] ranch goal: couldn't craft \w+_fence/), ctx),
  },
  craft_no_ingredients_per_bot_day: {
    about: "a craft that failed \"don't have the ingredients\" -- 6 on spark in 24h on 2026-11-14, 4 of them torches; a 2x2 run the server dropped left its ingredients in the grid or on the cursor",
    better: "lower", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/couldn't craft \w+: don't have the ingredients/), ctx),
  },
  shore_no_path_per_bot_day: {
    about: "a trip to the shore that failed No path -- ~250-310/bot in an hour on 2026-11-06, the 'shore' being the sea floor",
    better: "lower", tolerance: 0.5, floor: 2,
    value: (c, ctx) => perBotDay(c(/\] couldn't reach shore: No path/), ctx),
  },
  stores_with_own_kind_per_bot_day: {
    about: "a store that went into a chest already holding that item or its kind (2026-11-07; 0 before, every store took the nearest chest)",
    better: "higher", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\[store\] \w+ -> chest at .*which already holds/), ctx),
  },
  chest_consolidations_per_bot_day: {
    about: "one kind of item split between two chests, moved together in full stacks (2026-11-07; 0 before)",
    better: "higher", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] chest consolidation \(\w+\): .*\(ok=true\)/), ctx),
  },
  no_path_action_failures_per_bot_day: {
    about: "actions that failed 'No path to the goal' -- spark 262 and spark2 71 in the 24h to 2026-11-07, most with a partial path toward the goal thrown away",
    better: "lower", tolerance: 0.5, floor: 2,
    value: (c, ctx) => perBotDay(c(/OUTCOME \{.*"ok":false.*No path to the goal/), ctx),
  },
  stepped_goto_legs_per_bot_day: {
    about: "a search past its budget walked partway and searched again (2026-11-07; 0 before, every one failed)",
    better: "higher", tolerance: 0.5, floor: 1,
    value: (c, ctx) => perBotDay(c(/\] pathfinder: no whole path within the search limit/), ctx),
  },
  drowning_emergencies_per_bot_day: {
    about: "drowning reflexes fired -- ~320/bot-day on 2026-11-04, most from a nearby squid's or dolphin's air read as hers",
    better: "lower", tolerance: 0.5, floor: 3,
    value: (c, ctx) => perBotDay(c(/\] EMERGENCY: oxygen critical/), ctx),
  },
  store_destination_full_per_bot_day: {
    about: "deposits refused by a full chest -- ~60/bot-day on 2026-11-04; a full set of chests now gets another",
    better: "lower", tolerance: 0.5, floor: 5,
    value: (c, ctx) => perBotDay(c(/\[store\] couldn't deposit into chest at .*: destination full/), ctx),
  },
  trash_burned_per_bot_day: {
    about: "trash thrown into lava (2026-11-04, new) -- 0 before; only moves where lava is in sight of a bot carrying trash",
    better: "higher", tolerance: 0.9, floor: 0,
    value: (c, ctx) => perBotDay(c(/\] trash: threw /), ctx),
  },
};

export function measure(lines, hours) {
  const bots = new Set();
  for (const line of lines) {
    const m = line.match(/^\[([A-Z][A-Za-z0-9_]+)\] /);
    if (m) bots.add(m[1]);
  }
  const ctx = { bots: bots.size, hours };
  const count = (re) => { let n = 0; for (const l of lines) if (re.test(l)) n++; return n; };
  // Sums every number in the JSON object captured by `re`'s first group (ROUTINE_SKIPS lines).
  count.sumJson = (re) => {
    let total = 0;
    for (const l of lines) {
      const m = l.match(re);
      if (!m) continue;
      try { for (const v of Object.values(JSON.parse(m[1]))) total += Number(v) || 0; } catch { /* malformed line */ }
    }
    return total;
  };
  const values = {};
  for (const [name, metric] of Object.entries(METRICS)) {
    const v = metric.value(count, ctx);
    values[name] = v === null || Number.isNaN(v) ? null : Math.round(v * 1000) / 1000;
  }
  return { bots: [...bots].sort(), hours, values };
}

export function compare(current, baseline) {
  const rows = [];
  for (const [name, metric] of Object.entries(METRICS)) {
    const now = current.values[name];
    const then = baseline?.values?.[name];
    if (now === null || now === undefined || then === null || then === undefined) {
      rows.push({ name, now, then, status: "n/a" });
      continue;
    }
    const slack = Math.max(Math.abs(then) * metric.tolerance, metric.floor);
    const worse = metric.better === "lower" ? now - then : then - now;
    const status = worse > slack ? "REGRESSED" : worse < -slack ? "improved" : "ok";
    rows.push({ name, now, then, status });
  }
  return rows;
}

function gitCommit() {
  try {
    return execFileSync("git", ["rev-parse", "--short", "HEAD"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch { return null; }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const current = measure(readLines(), HOURS);
  current.host = HOST;
  current.recorded_at = new Date().toISOString();
  current.commit = gitCommit();
  const save = option("--save", null);
  if (save) writeFileSync(save, JSON.stringify(current, null, 2) + "\n");

  if (flag("--update")) {
    mkdirSync(BASELINE_DIR, { recursive: true });
    writeFileSync(BASELINE_FILE, JSON.stringify(current, null, 2) + "\n");
    console.log(`baseline recorded for ${HOST}: ${BASELINE_FILE} (bots: ${current.bots.join(", ")}, ${HOURS}h)`);
    for (const [k, v] of Object.entries(current.values)) console.log(`  ${k.padEnd(36)} ${v}`);
    process.exit(0);
  }

  const baseline = existsSync(BASELINE_FILE) ? JSON.parse(readFileSync(BASELINE_FILE, "utf8")) : null;
  if (!baseline) console.log(`no baseline yet for ${HOST} -- run with --update to record one`);
  const rows = compare(current, baseline);
  console.log(`behavior baseline -- host ${HOST}, last ${HOURS}h, bots: ${current.bots.join(", ") || "(none seen)"}`);
  console.log(`baseline: ${baseline ? `${baseline.recorded_at} @ ${baseline.commit}` : "none"}`);
  for (const r of rows) {
    console.log(`  ${r.status.padEnd(9)} ${r.name.padEnd(36)} now=${r.now ?? "-"}  baseline=${r.then ?? "-"}`);
  }
  const regressed = rows.filter((r) => r.status === "REGRESSED");
  console.log(regressed.length ? `${regressed.length} metric(s) regressed.` : "no regressions.");
  process.exit(regressed.length ? 1 : 0);
}
