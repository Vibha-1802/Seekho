import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createCache, transcribeRecording } from '../server/reconcile/pipeline.js';
import { validateResult } from '../server/reconcile/schema.js';
import { clipSupports, toTokens } from '../server/reconcile/reconcile.js';
import { confirmedText } from '../src/services/transcription/confirm.js';
import { createSession } from '../src/services/transcription/session.js';
import { phraseSurvival, score, summarise } from '../eval/metrics.js';
import { createApp } from '../server/app.js';

function wav(ms = 8000, level = 3000) {
  const data = Buffer.alloc(ms * 32);
  for (let i = 0; i < data.length; i += 2) data.writeInt16LE(level, i);
  const header = Buffer.alloc(44);
  header.write('RIFF', 0);
  header.writeUInt32LE(36 + data.length, 4);
  header.write('WAVE', 8);
  header.writeUInt32LE(data.length, 40);
  return Buffer.concat([header, data]);
}

// Mock provider result: one word every 400ms.
function said(text, { probability, times = true } = {}) {
  return {
    text,
    words: text.split(/\s+/).filter(Boolean).map((word, i) => ({
      word,
      startMs: times ? i * 400 : null,
      endMs: times ? i * 400 + 300 : null,
      ...(probability === undefined ? {} : { probability: typeof probability === 'number' ? probability : probability[word] ?? 0.95 }),
    })),
  };
}

// Full recording gets `full`; shorter clips get `clip` (default: nothing useful).
function engine(full, clip = { text: '', words: [] }) {
  return async (audio) => (audio.length >= wav().length ? full : clip);
}

async function run(sarvam, whisper, audio = wav(), options = {}) {
  const result = await transcribeRecording(audio, {
    engines: {
      sarvam: typeof sarvam === 'function' ? sarvam : engine(sarvam),
      whisper: typeof whisper === 'function' ? whisper : engine(whisper),
    },
    ...options,
  });
  assert.deepEqual(validateResult(result), []);
  return result;
}

const sure = { probability: 0.95 };

test('spec example: am is restored, the grammar error stays, "books" is recovered', async () => {
  const result = await run(
    said('I um live in Jaipur and I like reading.'),
    said('I am live in Jaipur and I like reading books.', sure),
  );
  assert.equal(result.reconciled_transcript, 'I am live in Jaipur and I like reading books.');
  assert.equal(result.raw_sarvam_transcript, 'I um live in Jaipur and I like reading.');
  assert.equal(result.agreement_statistics.recoveredWords, 1);
});

test('am/um stays uncertain without strong evidence, in either direction', async () => {
  for (const [sarvam, whisper] of [['I um here', 'I am here'], ['I am here', 'I um here']]) {
    const result = await run(said(sarvam), said(whisper, sure));
    assert.equal(result.unresolved_segments.length, 1);
    assert.deepEqual(result.unresolved_segments[0].options, sarvam === 'I um here' ? ['um', 'am'] : ['am', 'um']);
    assert.equal(result.learner_confirmed_transcript, null);
  }
});

test('am/um is settled when the clip re-check agrees, including a real um', async () => {
  const am = await run(engine(said('I um here'), said('I am here')), engine(said('I am here', sure), said('I am here', sure)));
  assert.equal(am.reconciled_transcript, 'I am here');
  const um = await run(engine(said('I um here'), said('I um here')), engine(said('I am here', sure), said('I um here', sure)));
  assert.equal(um.reconciled_transcript, 'I um here');
});

test('missing English words are recovered', async () => {
  const result = await run(said('मुझे पढ़ना पसंद है'), said('मुझे books पढ़ना पसंद है', sure));
  assert.equal(result.reconciled_transcript, 'मुझे books पढ़ना पसंद है');
});

test('missing Hindi words are recovered in their own script', async () => {
  const result = await run(said('I like पढ़ना', {}), said('I like बहुत पढ़ना', sure));
  assert.equal(result.reconciled_transcript, 'I like बहुत पढ़ना');
});

test('a hallucinated word with no sound behind it is rejected', async () => {
  const audio = wav(8000);
  audio.fill(0, 44 + 1000 * 32);
  const result = await run(said('I like tea'), said('I like tea thank you', sure), audio);
  assert.equal(result.reconciled_transcript, 'I like tea');
  assert.ok(result.aligned_tokens.filter((t) => t.whisper && !t.sarvam).every((t) => t.status === 'rejected'));
});

test('an unsupported low-probability word is not added but is flagged', async () => {
  const result = await run(said('I like tea'), said('I like green tea', { probability: { green: 0.3 } }));
  assert.equal(result.reconciled_transcript, 'I like tea');
  assert.equal(result.agreement_statistics.unresolved, 1);
});

test('code-switching with Romanised and Devanagari spellings agrees and keeps both originals', async () => {
  const result = await run(said('मुझे cricket खेलना अच्छा लगता है'), said('mujhe cricket khelna achha lagta hai', sure));
  assert.equal(result.agreement_statistics.agreement, 1);
  assert.equal(result.reconciled_transcript, 'मुझे cricket खेलना अच्छा लगता है');
  assert.equal(result.raw_whisper_transcript, 'mujhe cricket khelna achha lagta hai');
  assert.ok(result.aligned_tokens.some((t) => t.types.includes('script')));
});

test('different English words are not merged just because they sound close', async () => {
  const result = await run(said('I will ship it'), said('I will sheep it', sure));
  assert.equal(result.agreement_statistics.substitutions, 1);
});

test('repetitions, fillers, self-corrections, grammar errors and unfinished sentences survive', async () => {
  for (const line of [
    'I I want to to go',
    'so uh मतलब I umm think',
    'I goed no I went to market',
    'she do not likes it',
    'and then my',
  ]) {
    const result = await run(said(line), said(line, sure));
    assert.equal(result.reconciled_transcript, line);
  }
  const dropped = await run(said('I want to go'), said('I I want to go', sure));
  assert.ok(dropped.aligned_tokens.some((t) => t.types.includes('repetition')));
});

test('both engines agreeing on a wrong word is accepted: agreement is not accuracy', async () => {
  const result = await run(said('I leave in Jaipur'), said('I leave in Jaipur', sure));
  assert.equal(result.reconciled_transcript, 'I leave in Jaipur');
  assert.equal(result.agreement_statistics.agreement, 1);
});

test('both disagreeing completely leaves words unresolved, not invented', async () => {
  const result = await run(said('red mango tree'), said('blue river stone', { probability: 0.4 }));
  assert.equal(result.agreement_statistics.agreement, 0);
  assert.equal(result.agreement_statistics.unresolved, 3);
});

test('background noise: agreed words with low probability are kept when there is sound', async () => {
  const result = await run(said('hello there'), said('hello there', { probability: 0.1 }));
  assert.equal(result.reconciled_transcript, 'hello there');
});

test('silent recordings never reach a provider', async () => {
  let calls = 0;
  const spy = async () => { calls += 1; return said('Thank you for watching'); };
  const result = await run(spy, spy, wav(3000, 0));
  assert.equal(calls, 0);
  assert.equal(result.status, 'silent');
  assert.equal(result.reconciled_transcript, '');
  assert.equal(result.agreement_statistics.agreement, null);
});

test('different lengths and empty output are handled', async () => {
  const one = await run(said(''), said('hello friend', sure));
  assert.equal(one.agreement_statistics.agreement, null);
  const none = await run(said(''), said(''));
  assert.equal(none.status, 'empty');
});

test('missing timestamps and confidence stay null', async () => {
  const result = await run(said('I um here', { times: false }), said('I am here', { times: false }));
  assert.equal(result.aligned_tokens[1].startMs, null);
  assert.equal(result.aligned_tokens[1].confidence.whisper, null);
  assert.equal(result.aligned_tokens[1].status, 'uncertain');
  assert.equal(result.disputed_segments[0].startMs, null);
});

test('one provider failing gives a single, unverified transcript', async () => {
  const boom = async () => { throw new Error('down'); };
  for (const [a, b, name] of [[boom, engine(said('hi there', sure)), 'sarvam'], [engine(said('hi there')), boom, 'whisper']]) {
    const result = await run(a, b);
    assert.equal(result.cross_verified, false);
    assert.equal(result.reconciled_transcript, 'hi there');
    assert.equal(result.transcription_metadata.providers[name].status, 'failed');
    assert.equal(result.aligned_tokens[0].status, 'single_source');
  }
  const none = await run(boom, boom);
  assert.equal(none.status, 'failed');
  assert.equal(none.reconciled_transcript, '');
});

test('re-checks respect the limit and results are cached per session', async () => {
  let calls = 0;
  const count = (full) => async (audio) => { calls += 1; return engine(full)(audio); };
  const sarvam = count(said('a x b c d e y f g h i z j'));
  const whisper = count(said('a p b c d e q f g h i r j', sure));
  const cache = createCache();
  const options = { cache, session: 'one', maxRetries: 2 };
  await run(sarvam, whisper, wav(), options);
  assert.equal(calls, 6);
  const again = await run(sarvam, whisper, wav(), options);
  assert.equal(calls, 6);
  assert.equal(again.transcription_metadata.cached, true);
  await run(sarvam, whisper, wav(), { ...options, session: 'two' });
  assert.equal(calls, 12);
  cache.clear('one');
  await run(sarvam, whisper, wav(), options);
  assert.equal(calls, 18);
});

test('clip support needs the surrounding words', () => {
  const tokens = (text) => toTokens({ text });
  const [i, am, um, live] = tokens('I am um live');
  assert.equal(clipSupports(tokens('I am live'), am, i, live), true);
  assert.equal(clipSupports(tokens('I am live'), um, i, live), false);
  assert.equal(clipSupports(tokens('something else'), am, i, live), null);
});

test('learner answers change only the confirmed text', () => {
  const tokens = [{ index: 0, selected: 'I' }, { index: 1, selected: 'um' }, { index: 2, selected: '' }];
  assert.equal(confirmedText(tokens, { 1: 'am', 2: 'here' }), 'I am here');
});

test('the app shows the reconciled transcript and falls back to live words', async () => {
  function live() {
    return {
      onPartial() {}, onFinal() {}, async start() {}, sendAudio() {}, abort() {},
      async stop() { return [{ text: 'live words', words: [] }]; },
    };
  }
  const make = async (reconcile) => {
    const session = createSession({ mode: 'sarvam', available: { sarvam: true }, providers: { sarvam: live }, reconcile });
    await session.start();
    session.sendAudio(new Int16Array(16000));
    return (await session.stop())[0];
  };
  const result = await run(said('I um here'), said('I am here', sure));
  const merged = await make(async () => result);
  assert.equal(merged.provider, 'reconciled');
  assert.equal(merged.result.unresolved_segments.length, 1);
  const fallback = await make(async () => { throw new Error('offline'); });
  assert.equal(fallback.fullText, 'live words');
});

test('WER, CER, filler and grammar-error scoring', () => {
  const scored = score('I am live in um Jaipur', 'I live in Jaipur city');
  assert.deepEqual([scored.deletions, scored.insertions, scored.substitutions], [2, 1, 0]);
  assert.equal(summarise([scored]).wer, 0.5);
  assert.equal(summarise([scored]).fillers, 0);
  assert.equal(summarise([score('', '')]).wer, null);
  assert.equal(score('मुझे पसंद है', 'mujhe pasand hai').substitutions, 0);
  assert.deepEqual(phraseSurvival(['am live'], 'I am live here'), { found: 1, total: 1 });
});

test('/reconcile runs both engines over HTTP and keeps keys on the server', async () => {
  const fetchImpl = async (url) => {
    const json = (body) => ({ ok: true, status: 200, json: async () => body, text: async () => JSON.stringify(body) });
    if (url.endsWith('/health')) return json({ ready: true });
    if (url.includes('8790')) return json(said('I am here', sure));
    return json({ transcript: 'I am here', language_code: 'hi-IN', words: [] });
  };
  const server = createApp({ env: { SARVAM_API_KEY: 'secret-key' }, fetchImpl });
  await new Promise((done) => server.listen(0, '127.0.0.1', done));
  try {
    const response = await fetch(`http://127.0.0.1:${server.address().port}/reconcile`, {
      method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav(1000),
    });
    const text = await response.text();
    assert.equal(JSON.parse(text).cross_verified, true);
    assert.ok(!text.includes('secret-key'));
  } finally {
    server.close();
  }
});
