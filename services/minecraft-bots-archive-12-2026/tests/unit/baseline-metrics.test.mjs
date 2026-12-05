// Version: 1.0.0
//
// Unit checks: tests/baseline.mjs's measure() bot-name extraction (1.18.1). Direct finding while
// investigating minecraft-bots-tests-baseline.service's own "1 metric(s) regressed" failure: the
// regex only matched plain lowercase letters, so neither real bot's "[Amy_Builder] "/
// "[Babs_Miner] " log prefix (the 2026-11-26 role-suffixed rename) matched at all -- "bots:
// (none seen)", which silently floor-divided every per-bot-day metric by 1 instead of the real
// bot count via perBotDay()'s Math.max(1, ctx.bots) (every current measurement overstated 2x on
// a 2-bot fleet). This checks the fix directly against measure(), not just the regex in
// isolation, so a future change to this file's own line-counting keeps the same guarantee.
//
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/baseline-metrics.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { measure } from '../baseline.mjs';

test('measure: role-suffixed bot names (Amy_Builder, Babs_Miner) are recognized, not just plain letters', () => {
  const lines = [
    '[Amy_Builder] path_update status=success nodes=1 visited=1 cost=1.0 time=1ms pos=(0,64,0)',
    '[Babs_Miner] path_update status=success nodes=1 visited=1 cost=1.0 time=1ms pos=(0,64,0)',
    '[Babs_Miner] died at (0, 64, 0): fell out of the world',
  ];
  const result = measure(lines, 24);
  assert.deepEqual(result.bots, ['Amy_Builder', 'Babs_Miner']);
});

test('measure: a real bot count of 2 halves the per-bot-day rate the old 1-bot floor would have doubled', () => {
  const lines = [
    '[Amy_Builder] died at (0, 64, 0): fell out of the world',
    '[Babs_Miner] died at (0, 64, 0): fell out of the world',
  ];
  const result = measure(lines, 24);
  assert.equal(result.bots.length, 2, 'both bots must be counted for perBotDay to divide correctly');
  assert.equal(result.values.deaths_per_bot_day, 1, '2 deaths / 2 bots / 1 day -- not 2, which Math.max(1, 0) would have given');
});

test('measure: plain, unsuffixed names still work (no regression for a fleet without role suffixes)', () => {
  const lines = ['[Amy] goal_reached', '[Babs] goal_reached'];
  const result = measure(lines, 24);
  assert.deepEqual(result.bots, ['Amy', 'Babs']);
});
