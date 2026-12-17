import { test } from 'node:test';
import assert from 'node:assert/strict';
import { browserLang, playSegments, saidIt } from '../src/utils/voice.js';
import { saveRecording } from '../src/services/recordings.js';

test('fallback speaks each segment in its own language', async () => {
  const spoken = [];
  globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  globalThis.speechSynthesis = {
    getVoices: () => [],
    speak: (u) => { spoken.push([u.text, u.lang, u.rate]); u.onend(); },
    cancel() {},
  };
  const segments = [
    { text: 'अब ऐसे कहें:', lang: 'hi', role: 'explanation' },
    { text: 'I live in Jaipur.', lang: 'en', role: 'target' },
  ];
  const logs = [];
  const run = playSegments(segments, { fetchAudio: () => Promise.reject(new Error('no voice')), speed: 'slow', rate: 1, log: (l) => logs.push(l) });
  await run.done;
  assert.deepEqual(spoken, [['अब ऐसे कहें:', 'hi-IN', 1], ['I live in Jaipur.', 'en-IN', 0.75]]);
  assert.equal(logs.length, 2);
  assert.match(logs[1], /en-IN/);
  assert.equal(browserLang({ lang: 'en' }), 'en-IN');
});

test('say it with me matches gently, without scores', () => {
  assert.equal(saidIt('i live in jaipur', 'I live in Jaipur.'), true);
  assert.equal(saidIt('main jaipur se hoon', 'I live in Jaipur.'), false);
});

test('opt-in off means no audio is saved', async () => {
  const saved = [];
  const store = { put: async (id, blob) => saved.push([id, blob]) };
  assert.equal(await saveRecording('a1', 'blob', { enabled: false, store }), false);
  assert.equal(saved.length, 0);
  assert.equal(await saveRecording('a1', 'blob', { enabled: true, store }), true);
  assert.deepEqual(saved, [['a1', 'blob']]);
});
