// Version: 1.3.0
//
// 1.3.0 (2026-12-04, direct operator report: "a lot of claims of command argument mismatches"):
// index.js 4.20.0 changed commandSignature()'s parse-failure fallback from the raw reply to
// commands.js's new matchedCommandText() -- updated this file's own hand-mirrored copy to match
// (see this file's own header on why it mirrors rather than imports), and its "falls back to the
// raw reply" test, which directly asserted the now-superseded behavior. Added a new test for the
// real motivating case: two different narrations wrapping the SAME invalid command must now be
// the same signature, which they weren't before this fix. (truncCommandMessage() was tried first
// and found wrong for this -- it only trims trailing text after a match, keeping any narration
// prefix, so it never actually stripped the differing narration either; caught by this exact test
// failing against that first attempt.)
//
// 1.2.0 (2026-11-29, MINECRAFT_BOTS_RESTART_PLAN.md Phase 30): new source-scan check confirming
// decisionTick()'s NOTICE path now also calls curriculum.js's diagnoseStall() and appends its
// result -- Phase 20's own NOTICE text never said why to stop repeating, only that the model
// should; this is the real fix for that gap, not just a logging improvement.
//
// 1.1.0 (2026-11-29, direct instruction following "evaluate their actions for useful progress"):
// the NOTICE text alone (4.10.0, below) was confirmed live to be insufficient -- the model ignored
// it for 150-245 consecutive ticks on both bots. index.js 4.13.0 adds a hard refusal past
// STALL_HARD_BLOCK_THRESHOLD repeats, mirrored here the same way trackStall() mirrors the original
// counting logic -- see shouldHardBlock() below.
//
// 1.0.0
//
// Unit checks: index.js's decision-stall detector (4.10.0). Direct instruction ("fix that"),
// following up on the muse planning/retry gap flagged -- not fixed -- when the two live
// deadlocks (guard false-block, stuck pathfinding) were closed. Confirmed live: neither bot was
// BLOCKED or STUCK anymore, but both kept re-issuing the exact same already-failed command
// forever -- Babs alternating `craftRecipe("stone_pickaxe", ...)` (needs cobblestone she had
// none of) and `collectBlocks("cobblestone", ...)` (needs a pickaxe she had none of); Amy
// retrying `craftRecipe("bed", 1)` after "Invalid item type: bed" every single tick.
//
// commandSignature() is tested against the REAL commands.js (safe to import directly -- it has
// no live mineflayer/network side effects at module scope, confirmed live, unlike index.js
// itself, which connects to the real game server on import -- examples.test.mjs's own header has
// the full reasoning for why index.js can never be imported here). The stall-counting logic
// itself is a few lines inlined directly in decisionTick() (closing over module-level state), not
// its own exported function, so this file mirrors it by hand in trackStall() below -- the same
// tradeoff metrics.test.mjs/examples.test.mjs already accepted, documented there and here rather
// than silently diverging. Keep in sync with index.js's own decisionTick() by hand.
//
// This file does not import tests/unit/_harness.mjs -- see stuck-burst.test.mjs's own header for
// why that import now throws for every file that uses it.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/decision-stall.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { parseCommandMessage, matchedCommandText } from '../../commands.js';

const indexSrc = await readFile(fileURLToPath(new URL('../../index.js', import.meta.url)), 'utf8');

function commandSignature(reply) {
  const parsed = parseCommandMessage(reply);
  return typeof parsed === "string" ? matchedCommandText(reply) : `${parsed.commandName}(${JSON.stringify(parsed.args)})`;
}

const STALL_REPEAT_THRESHOLD = 3;
const STALL_HARD_BLOCK_THRESHOLD = 6;

// Mirrors decisionTick()'s own inline logic: given the running state and this tick's inputs,
// returns the new {lastCommandSignature, stalledRepeats}. This attempt itself always counts as
// at least one, so a threshold of 3 is crossed BY the 3rd identical, no-progress attempt, not
// only after it -- matching pathfinding.js's own stuck-burst detector's framing exactly.
function trackStall(state, signature, inventoryChanged) {
  const matches = signature === state.lastCommandSignature && !inventoryChanged;
  const stalledRepeats = matches ? state.stalledRepeats + 1 : 1;
  return { lastCommandSignature: signature, stalledRepeats };
}

// Mirrors decisionTick()'s own refusal check (4.13.0): evaluated BEFORE this tick's attempt is
// counted, against the streak left over from the previous tick -- so this is "would the real
// decisionTick refuse to even run this", not "has it now crossed the threshold".
function shouldHardBlock(state, signature) {
  return signature === state.lastCommandSignature && state.stalledRepeats >= STALL_HARD_BLOCK_THRESHOLD;
}

test('commandSignature: two different narrations wrapping the identical command are the same signature', () => {
  const a = commandSignature('Let\'s get cobblestone. !collectBlocks("cobblestone", 3)');
  const b = commandSignature('Need stone for a pickaxe -- !collectBlocks("cobblestone", 3)');
  assert.equal(a, b);
});

test('commandSignature: different args are different signatures', () => {
  const a = commandSignature('!collectBlocks("cobblestone", 3)');
  const b = commandSignature('!collectBlocks("iron_ore", 3)');
  assert.notEqual(a, b);
});

test('commandSignature: an unparseable command falls back to just the matched command text, never throws', () => {
  const reply = '!notARealCommand("x")';
  assert.doesNotThrow(() => commandSignature(reply));
  assert.equal(commandSignature(reply), reply); // no narration here, so the matched text is the whole string
});

test('commandSignature: two different narrations wrapping the SAME invalid command are still the same signature (2026-12-04 fix)', () => {
  // Direct finding, 2026-12-04 (operator report): before this fix, the fallback was the full raw
  // reply including narration, so Amy's 14 consecutive !stripMine(target_y=-59) failures in ~11
  // min -- each with slightly different narration -- never once matched the previous tick's
  // signature, and the stall tracker never saw them as a stall at all.
  const a = commandSignature('Punching the oak_log to get planks. !breakBlock("oak_log")');
  const b = commandSignature('I need planks, breaking the log first. !breakBlock("oak_log")');
  assert.equal(a, b);
});

test('Decision stall: the same command with zero inventory change, 3 ticks running, crosses the threshold', () => {
  let state = { lastCommandSignature: null, stalledRepeats: 0 };
  const sig = commandSignature('!craftRecipe("bed", 1)');
  state = trackStall(state, sig, false);
  assert(state.stalledRepeats < STALL_REPEAT_THRESHOLD, 'first attempt: no streak yet');
  state = trackStall(state, sig, false);
  assert(state.stalledRepeats < STALL_REPEAT_THRESHOLD, 'second identical attempt: not over the threshold yet');
  state = trackStall(state, sig, false);
  assert(state.stalledRepeats >= STALL_REPEAT_THRESHOLD, 'third identical attempt in a row crosses it');
});

test('Decision stall: a real inventory change resets the streak even if the command repeats', () => {
  let state = { lastCommandSignature: null, stalledRepeats: 0 };
  const sig = commandSignature('!collectBlocks("oak_log", 1)');
  state = trackStall(state, sig, false);
  state = trackStall(state, sig, false);
  state = trackStall(state, sig, true); // this attempt actually collected a log
  assert.equal(state.stalledRepeats, 1, 'genuine progress must clear the streak back down to just this one attempt');
  state = trackStall(state, sig, false);
  assert(state.stalledRepeats < STALL_REPEAT_THRESHOLD, 'streak restarts after the reset, not where it left off');
});

test('Decision stall: a different command never accumulates toward the old one\'s streak', () => {
  let state = { lastCommandSignature: null, stalledRepeats: 0 };
  state = trackStall(state, commandSignature('!craftRecipe("stone_pickaxe", 1)'), false);
  state = trackStall(state, commandSignature('!craftRecipe("stone_pickaxe", 1)'), false);
  state = trackStall(state, commandSignature('!collectBlocks("cobblestone", 3)'), false); // switched commands
  assert.equal(state.stalledRepeats, 1, 'switching commands resets the streak to just this one attempt');
});

test('Hard block: a command repeating below the hard-block threshold still runs', () => {
  let state = { lastCommandSignature: null, stalledRepeats: 0 };
  const sig = commandSignature('!goToSurface()');
  for (let i = 0; i < STALL_HARD_BLOCK_THRESHOLD - 1; i++) {
    assert.equal(shouldHardBlock(state, sig), false, `attempt ${i + 1}: must not be blocked yet`);
    state = trackStall(state, sig, false);
  }
});

test('Hard block: a command repeating at or past the hard-block threshold is refused', () => {
  let state = { lastCommandSignature: null, stalledRepeats: 0 };
  const sig = commandSignature('!goToSurface()');
  for (let i = 0; i < STALL_HARD_BLOCK_THRESHOLD; i++) state = trackStall(state, sig, false);
  assert.equal(state.stalledRepeats, STALL_HARD_BLOCK_THRESHOLD);
  assert.equal(shouldHardBlock(state, sig), true, 'the next identical attempt must be refused outright');
  // ...and stays refused on every further tick, not just the one that crossed the line.
  assert.equal(shouldHardBlock(state, sig), true, 'still refused one tick later');
});

test('Hard block: switching to a genuinely different command is never blocked, however long the old streak was', () => {
  let state = { lastCommandSignature: null, stalledRepeats: 0 };
  const sig = commandSignature('!goToSurface()');
  for (let i = 0; i < STALL_HARD_BLOCK_THRESHOLD + 5; i++) state = trackStall(state, sig, false);
  const otherSig = commandSignature('!collectBlocks("oak_log", 1)');
  assert.equal(shouldHardBlock(state, otherSig), false, 'a different command is never refused by the old streak');
});

test('index.js: decisionTick() hard-refuses a command past the hard-block threshold instead of running it again', () => {
  const body = between(indexSrc, 'async function decisionTick()', 'guardedInterval(decisionTick');
  assert.match(body, /stalledRepeats\s*>=\s*STALL_HARD_BLOCK_THRESHOLD/, 'the refusal must be gated on the hard-block threshold constant');
  assert.match(body, /refused to run/i, 'the refusal text must actually say the command was refused');
  // The refusal must `return` before reaching executeCommand -- otherwise it is only a second
  // NOTICE, not an actual refusal to run the command again.
  const refusalIdx = body.search(/stalledRepeats\s*>=\s*STALL_HARD_BLOCK_THRESHOLD/);
  const executeIdx = body.indexOf('await executeCommand(bot, reply');
  assert(refusalIdx >= 0 && executeIdx > refusalIdx, 'the hard-block check must come before executeCommand runs');
});

// The checks above only verify this file's own hand-written mirror of decisionTick()'s logic --
// real regression coverage for index.js itself needs to look at its actual source text, the same
// approach decision-tick-guard.test.mjs already uses for the same reason (index.js can't be
// imported directly -- see that file's own header).
test('index.js: decisionTick() actually computes a command signature and compares real inventory before/after', () => {
  const body = between(indexSrc, 'async function decisionTick()', 'guardedInterval(decisionTick');
  assert.match(body, /commandSignature\(reply\)/, 'must compute a real signature from this tick\'s reply');
  assert.match(body, /beforeInventory\s*=\s*describeInventory\(\)/, 'must snapshot inventory before executing');
  assert.match(body, /beforeInventory\s*===\s*describeInventory\(\)/, 'must compare against a fresh after-snapshot, not a stale one');
});

test('index.js: decisionTick() warns the model only once a real stall streak crosses the threshold', () => {
  const body = between(indexSrc, 'async function decisionTick()', 'guardedInterval(decisionTick');
  assert.match(body, /stalledRepeats\s*>=\s*STALL_REPEAT_THRESHOLD/, 'the NOTICE must be gated on the real threshold constant');
  assert.match(body, /stop repeating it/i, 'the NOTICE text must actually tell the model to stop repeating');
});

test('index.js: decisionTick() diagnoses a stall with a real, data-driven reason instead of only advising it to stop', () => {
  const body = between(indexSrc, 'async function decisionTick()', 'guardedInterval(decisionTick');
  assert.match(body, /diagnoseStall\(/, 'must actually call the new diagnoser, not just the generic NOTICE');
  // Must be inside the same STALL_REPEAT_THRESHOLD branch as the generic NOTICE, not a separate,
  // unconditional path that would fire even when nothing is actually stalled.
  const noticeIdx = body.search(/stop repeating it/i);
  const diagnoseIdx = body.indexOf('diagnoseStall(');
  assert(noticeIdx >= 0 && diagnoseIdx > noticeIdx, 'the diagnosis must be appended after the generic NOTICE, in the same branch');
});

function between(source, start, end) {
  const from = source.indexOf(start);
  assert(from >= 0, `marker not found: ${start}`);
  const to = source.indexOf(end, from + start.length);
  assert(to > from, `end marker not found: ${end}`);
  return source.slice(from, to);
}
