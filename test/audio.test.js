import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import voices from '../src/data/voices.json' with { type: 'json' };
import { auditionPlan, libraryPlan } from '../scripts/audioPlan.js';
import { generate } from '../scripts/generate-audio.js';
import data from '../src/data/characters.json' with { type: 'json' };
import { getFeedback } from '../src/utils/getFeedback.js';
import { toSpeechText } from '../src/utils/speechText.js';

const plan = libraryPlan();
const ok = () => Promise.resolve(Response.json({ audios: [Buffer.from('mp3').toString('base64')] }));
const run = (root, items, extra) =>
  generate(items, { apiKey: 'test', root, manifest: true, fetchImpl: ok, wait: async () => {}, log: () => {}, ...extra });

test('15 library clips and 5 auditions, each with a unique file', () => {
  assert.equal(plan.length, 15);
  assert.equal(new Set(plan.map((i) => i.path)).size, 15);
  assert.equal(auditionPlan().length, 5);
  assert.deepEqual(auditionPlan().map((i) => i.body.speaker), ['ishita', 'ratan', 'simran', 'aditya', 'shubh']);
});

test('requests stay inside the documented ranges and never send pitch or loudness', () => {
  for (const { body } of plan) {
    assert.ok(body.pace >= 0.5 && body.pace <= 2);
    assert.ok(body.temperature >= 0.01 && body.temperature <= 1);
    assert.ok(body.text.length <= 2500);
    assert.ok(!('pitch' in body) && !('loudness' in body));
  }
});

test('Hindi words reach the voice in Devanagari', () => {
  const romanHindi = /\b(accha|wah|nahi|aaram|hoon|chalo|yaar|arre|shabash|namaste|batao|bahut|koi|baat|ek|aur)\b/i;
  const onScreen = data.characters.flatMap((c) => [
    ...Object.values(c.samples),
    c.promptIntro,
    ...data.tones.map((t) => getFeedback(c.id, t.id, data.demo.baseMessage).text),
  ]);
  for (const text of onScreen) assert.doesNotMatch(toSpeechText(text), romanHindi, text);
  for (const shown of Object.keys(voices.speech)) {
    assert.ok(onScreen.some((text) => text.includes(shown)), `unused phrase: ${shown}`);
  }
});

test('existing files are skipped, changes are reported, force regenerates', async () => {
  const root = mkdtempSync(join(tmpdir(), 'didi-'));
  try {
    const items = plan.slice(0, 2);
    assert.equal((await run(root, items)).made, 2);
    const again = await run(root, items, { fetchImpl: () => assert.fail('no API call expected') });
    assert.deepEqual([again.made, again.skipped, again.stale], [0, 2, []]);
    const changed = [{ ...items[0], body: { ...items[0].body, speaker: 'ritu' } }];
    assert.deepEqual((await run(root, changed)).stale, [items[0].key]);
    assert.equal((await run(root, changed, { force: true })).made, 1);
    const saved = JSON.parse(readFileSync(join(root, 'src/data/audioManifest.json'), 'utf8'));
    assert.equal(saved[items[0].key].speaker, 'ritu');
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('an API error stops the run, is not retried and writes no file', async () => {
  const root = mkdtempSync(join(tmpdir(), 'didi-'));
  let calls = 0;
  const denied = async () => { calls += 1; return new Response('no credits', { status: 403 }); };
  try {
    await assert.rejects(run(root, plan.slice(0, 3), { fetchImpl: denied }), /403 no credits/);
    assert.equal(calls, 1);
    assert.ok(!existsSync(join(root, plan[0].path)));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
