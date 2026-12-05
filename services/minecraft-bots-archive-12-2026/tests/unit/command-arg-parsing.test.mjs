// Version: 1.0.0
//
// Unit checks: commands.js 1.9.0's two parsing fixes, direct operator report ("a lot of claims of
// command argument mismatches, of providing too few or too many arguments to various commands"):
// (1) optional trailing params with a declared `default` (!goToCoordinates's `closeness`, omitted
// 25+ times live even though skills.js's own goToPosition() already defaults it to 2); (2)
// tolerating a `name=value` prefix per argument (!stripMine(target_y=-59), 14 occurrences from
// Amy in ~11 min, previously collapsed the whole arg list to "0 args" with no hint the real
// problem was syntax).
//
// commands.js is safe to import directly -- no live mineflayer/network side effects at module
// scope, same precedent decision-stall.test.mjs/stop-cancel-only.test.mjs already established.
// Run every file: node tests/unit.test.mjs; this one alone: node --test tests/unit/command-arg-parsing.test.mjs

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseCommandMessage } from '../../commands.js';

test('!goToCoordinates: omitting the trailing optional closeness arg uses its default (2), not a rejection', () => {
  const parsed = parseCommandMessage('!goToCoordinates(10, 64, -20)');
  assert.equal(typeof parsed, 'object', `expected a parsed command, got: ${parsed}`);
  assert.deepEqual(parsed, { commandName: '!goToCoordinates', args: [10, 64, -20, 2] });
});

test('!goToCoordinates: an explicit closeness still overrides the default', () => {
  const parsed = parseCommandMessage('!goToCoordinates(10, 64, -20, 5)');
  assert.deepEqual(parsed, { commandName: '!goToCoordinates', args: [10, 64, -20, 5] });
});

test('a command with no optional params still rejects the wrong arg count, with the old plain wording', () => {
  const parsed = parseCommandMessage('!collectBlocks("oak_log")');
  assert.equal(parsed, 'Command !collectBlocks was given 1 args, but requires 2 args.');
});

test('too many args is still rejected even when the command has an optional trailing param', () => {
  const parsed = parseCommandMessage('!goToCoordinates(10, 64, -20, 5, 99)');
  assert.equal(parsed, 'Command !goToCoordinates was given 5 args, but requires between 3 and 4 args.');
});

test('too few args (below even the required count) is still rejected, with the "between" wording', () => {
  const parsed = parseCommandMessage('!goToCoordinates(10, 64)');
  assert.equal(parsed, 'Command !goToCoordinates was given 2 args, but requires between 3 and 4 args.');
});

test('!stripMine(target_y=-59): a named-argument prefix is tolerated and discarded, mapped positionally', () => {
  const parsed = parseCommandMessage('!stripMine(target_y=-59, 32)');
  assert.equal(typeof parsed, 'object', `expected a parsed command, got: ${parsed}`);
  assert.equal(parsed.commandName, '!stripMine');
  assert.equal(parsed.args[0], -59);
});

test('named-argument syntax works alongside plain positional args in the same call', () => {
  const parsed = parseCommandMessage('!goToCoordinates(x=10, y=64, z=-20)');
  assert.deepEqual(parsed, { commandName: '!goToCoordinates', args: [10, 64, -20, 2] });
});

test('plain bare-literal calls (the documented, normal case) are completely unaffected', () => {
  const parsed = parseCommandMessage('!collectBlocks("oak_log", 3)');
  assert.deepEqual(parsed, { commandName: '!collectBlocks', args: ['oak_log', 3] });
});
