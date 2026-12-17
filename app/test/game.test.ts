import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { clock, sides, turnOf, word, type Match } from '../src/lib/game.ts';
import { en, ja } from '../src/lib/strings.ts';

const match = (over: Partial<Match> = {}): Match => ({
  id: 'm', player1_id: 'a', player2_id: 'b', player1_username: 'ann', player2_username: 'bo',
  mode: 'normal', status: 'active', target_letters: 3, current_turn_user_id: 'a',
  current_set_clip_id: null, player1_letters: 1, player2_letters: 2, winner_id: null,
  last_activity: '2026-12-16T00:00:00Z', turn_seconds_left: 100, ...over,
});

test('the word matches the game length', () => {
  assert.equal(word(3).join(''), 'SK8');
  assert.equal(word(5).join(''), 'SKATE');
});

test('each player sees their own side', () => {
  assert.deepEqual(sides(match(), 'b').me, { id: 'b', name: 'bo', letters: 2 });
  assert.deepEqual(sides(match(), 'b').them, { id: 'a', name: 'ann', letters: 1 });
});

test('whose move and what kind', () => {
  assert.equal(turnOf(match(), 'a'), 'mySet');
  assert.equal(turnOf(match(), 'b'), 'theirSet');
  assert.equal(turnOf(match({ current_set_clip_id: 'c' }), 'a'), 'myAttempt');
  assert.equal(turnOf(match({ current_set_clip_id: 'c' }), 'b'), 'theirAttempt');
  assert.equal(turnOf(match({ status: 'completed', winner_id: 'b' }), 'a'), 'lost');
  assert.equal(turnOf(match({ status: 'pending' }), 'a'), 'waiting');
  assert.equal(turnOf(match({ status: 'abandoned' }), 'a'), 'ended');
});

test('clock formatting', () => {
  assert.equal(clock(179.9), '2:59');
  assert.equal(clock(-4), '0:00');
  assert.equal(clock(86400), '24h 0m');
});

test('Japanese has every string with the same placeholders', () => {
  const slots = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
  for (const key of Object.keys(en) as (keyof typeof en)[]) {
    assert.ok(ja[key], key);
    assert.deepEqual(slots(ja[key]), slots(en[key]), key);
  }
});

test('the app is portrait and asks for no background permissions', () => {
  const { expo } = JSON.parse(readFileSync(new URL('../app.json', import.meta.url), 'utf8'));
  const audio = expo.plugins.find((p: unknown) => Array.isArray(p) && p[0] === 'expo-audio');
  assert.equal(audio[1].enableBackgroundPlayback, false);
  assert.equal(expo.orientation, 'portrait');
});
