import { test } from 'node:test';
import assert from 'node:assert/strict';
import data from '../src/data/characters.json' with { type: 'json' };
import { getFeedback, isSafe } from '../src/utils/getFeedback.js';

const base = data.demo.baseMessage;
const all = data.characters.flatMap((c) => data.tones.map((t) => [c, t.id]));

test('5 characters x 3 tones give 15 different wordings', () => {
  const texts = new Set(all.map(([c, t]) => getFeedback(c.id, t, base).text));
  assert.equal(texts.size, 15);
});

test('strength comes first and the fix is kept', () => {
  for (const [c, t] of all) {
    const f = getFeedback(c.id, t, base);
    assert.ok(f.praise.endsWith('You said the idea clearly.'));
    assert.match(f.tryText, /'I live in' instead of 'I am live in'/);
    assert.ok(f.text.startsWith(f.praise));
  }
});

test('no character text uses blocked words or scores', () => {
  for (const c of data.characters) {
    const { tones, samples, oneLine, personality, catchphrase, defaultStrength, promptIntro } = c;
    const strings = [oneLine, personality, catchphrase, defaultStrength, promptIntro,
      ...Object.values(samples), ...Object.values(tones).flatMap(Object.values)];
    for (const s of strings) assert.ok(isSafe(s), `${c.id}: ${s}`);
  }
});

test('judgmental input is dropped and a strength is still given', () => {
  const f = getFeedback('didi', 'gentle', "That was wrong. You scored 3/10. Try 'I go' instead of 'I goes'.");
  assert.ok(isSafe(f.text), f.text);
  assert.ok(f.praise.includes(data.characters[0].defaultStrength));
});

test('only one fix is passed on', () => {
  const f = getFeedback('pari', 'playful', "Nice. Try 'a' instead of 'b'. Try 'c' instead of 'd'.");
  assert.ok(f.tryText.includes("'a' instead of 'b'"));
  assert.ok(!f.text.includes("'c'"));
});

test('apostrophes and $ in the learner words survive', () => {
  const f = getFeedback('bruno', 'gentle', "Good. Try 'I don't pay $5' instead of 'I am not pay $5'.");
  assert.ok(f.tryText.includes("'I don't pay $5' instead of 'I am not pay $5'"));
});

test('unknown ids and empty messages fall back safely', () => {
  const f = getFeedback('nobody', 'loud', '');
  assert.equal(f.tryText, '');
  assert.ok(f.praise.length > 0);
});
