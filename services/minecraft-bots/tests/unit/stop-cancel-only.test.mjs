// Version: 1.0.1
//
// 1.0.1 (2026-12-04, fleet health check): both executeCommand call-site regexes required an exact
// trailing "});" -- index.js 4.18.0 now wraps both calls in truncateResult(...), changing the
// trailing parens to "}));". Widened to "\}\)+;" (one closing brace, one or more closing parens,
// then the semicolon) so the check still targets the real call sites instead of breaking on an
// unrelated, legitimate wrapping change; the preemptEqual presence/absence assertions themselves
// are unchanged.
//
// New (2026-11-28, direct request -- "they still claim things that are not possible, as they are
// not moving in world"): regression for commands.js 1.2.0's new cancelOnly flag and index.js
// 4.9.0's preemptEqual wiring. Live evidence on spark: Babs ran !followPlayer at 14:52 (skills.js's
// own docstring: "endlessly ... until interrupted"), which permanently held DIRECT_COMMAND-tier
// arbiter control -- every later command, including repeated !stop attempts, was refused with
// "something higher-priority is active" for the next ~2 hours, while handleChatMessage kept
// speaking each attempt's narration before learning the real command had failed.
//
// Deliberately does NOT import tests/unit/_harness.mjs: its INDEX_MODULES/ACTION_MODULES file
// lists (self-defense.js, chat.js, action-search.js, ...) still name files archived by the
// Phase 5 rewrite, so importing it throws ENOENT before any check runs (confirmed live on
// dgx-spark, 2026-11-28 -- every file in this directory currently fails at import for the same
// reason, including via tests/unit.test.mjs's own first line). This file imports commands.js and
// arbiter.js directly instead -- both confirmed side-effect-free at module scope (no mineflayer
// connection; only arbiter/skills/world/equipment/minecraft-data imports) -- and reads index.js's
// own source text for the one check that needs the real chat-handling call site.
//
// Run alone: node tests/unit/stop-cancel-only.test.mjs

import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import { performCommand, getCommand } from '../../commands.js';
import * as arbiter from '../../arbiter.js';

function makeBot() {
  return {
    pathfinder: { setGoal() {} },
    pvp: { target: null, stop() {} },
    collectBlock: { cancelTask() {} },
    stopDigging() {},
    clearControlStates() {},
    currentWindow: null,
    isSleeping: false,
    interrupt_code: false,
  };
}

test('!stop is registered cancelOnly', () => {
  assert.equal(getCommand('!stop').cancelOnly, true,
    'performCommand only skips arbiter negotiation for a command explicitly marked cancelOnly');
});

test('!stop breaks an endless skill permanently wedging DIRECT_COMMAND control (live bug, Babs, 2026-11-28)', async () => {
  const bot = makeBot();
  // Stands in for !followPlayer/!stay(-1): an endless skill that acquired DIRECT_COMMAND and
  // never releases it on its own -- exactly what held Babs for ~2 hours live.
  const wedge = await arbiter.requestControl(bot, arbiter.OWNERS.DIRECT_COMMAND);
  assert(wedge, 'sanity: the wedge itself acquires control');
  assert.equal(arbiter.isBusy(), true);

  // waitMs is irrelevant to the fix itself (cancelOnly skips requestControl entirely) but keeps
  // this check fast rather than slow-failing against the old, unfixed code's default 3000ms wait.
  const result = await performCommand(bot, '!stop', [], { waitMs: 50 });

  assert.equal(result, 'Stopped.',
    '!stop must actually run, not be refused behind the very wedge it exists to break');
  assert.equal(arbiter.isBusy(), false, '!stop must clear the arbiter, freeing every lower/equal tier');
  assert.equal(wedge.token.preempted, true,
    'the wedged holder is told it was preempted, not left to assume its loop finished cleanly');
});

test('an ordinary action command (not cancelOnly) is still refused while something else holds control', async () => {
  const bot = makeBot();
  const holder = await arbiter.requestControl(bot, arbiter.OWNERS.DIRECT_COMMAND);
  const result = await performCommand(bot, '!goToPlayer', ['CanisLupisM', 5], { waitMs: 50 });
  assert.match(result, /could not get control/,
    'cancelOnly must stay specific to !stop, never become a blanket arbiter bypass for every action');
  holder.release();
});

test('index.js: the chat-issued DIRECT_COMMAND call passes preemptEqual, decisionTick\'s own GOAL_STEP call does not', async () => {
  const src = (await readFile(new URL('../../index.js', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');

  const chatSite = src.match(/executeCommand\(bot, reply, \{[^}]*OWNERS\.DIRECT_COMMAND[^}]*\}\)+;/);
  assert(chatSite, 'expected to find handleChatMessage\'s own DIRECT_COMMAND-tier executeCommand call');
  assert.match(chatSite[0], /preemptEqual:\s*true/,
    'a live player\'s new command must be able to replace an older one at the same tier -- otherwise ' +
    'a bot wedged on an endless skill (e.g. !followPlayer) can only ever be freed by the literal word "!stop"');

  const goalStepSite = src.match(/executeCommand\(bot, reply, \{[^}]*OWNERS\.GOAL_STEP[^}]*\}\)+;/);
  assert(goalStepSite, 'expected to find decisionTick\'s own GOAL_STEP-tier executeCommand call');
  assert.doesNotMatch(goalStepSite[0], /preemptEqual/,
    'GOAL_STEP must never self-preempt -- a live player command waiting out a GOAL_STEP action must ' +
    'not get bumped by the bot\'s own next idle-tick step');
});
