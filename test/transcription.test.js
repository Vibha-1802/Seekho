import { test } from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { WebSocket, WebSocketServer } from 'ws';
import { createApp } from '../server/app.js';
import WhisperProvider, { mergeWords } from '../src/services/transcription/WhisperProvider.js';
import TranscriptionProvider from '../src/services/transcription/TranscriptionProvider.js';
import { createSession } from '../src/services/transcription/session.js';
import { buildTranscript } from '../src/services/transcription/transcript.js';
import { pcmToWav } from '../src/services/audio/wav.js';
import { registerMetric, runMetrics } from '../src/metrics/index.js';

const second = () => new Int16Array(16000).fill(3000);
const word = (w, startMs, endMs) => ({ word: w, startMs, endMs });

async function listen(server) {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return server.address().port;
}

test('transcript keeps the documented shape; no metrics are registered', () => {
  const t = buildTranscript('sarvam', [{ text: 'मेरा नाम Priya है', startMs: 0, endMs: 900, final: true }], { audioDurationMs: 1000, recordingId: 'r' });
  assert.deepEqual(t, { provider: 'sarvam', fullText: 'मेरा नाम Priya है', segments: [{ text: 'मेरा नाम Priya है', startMs: 0, endMs: 900, words: [] }], audioDurationMs: 1000, recordingId: 'r' });
  assert.deepEqual(runMetrics(t), {});
  registerMetric('segments', (x) => x.segments.length);
  assert.deepEqual(runMetrics(t), { segments: 1 });
});

test('overlapping chunks merge without repeating words', () => {
  const merged = mergeWords([word('I', 0, 300), word('live', 3600, 3900)], [word('live', 3100, 3300), word('live', 3600, 3900), word('in', 4000, 4200)], 3500);
  assert.deepEqual(merged.map((w) => w.word), ['I', 'live', 'in']);
});

test('Whisper sends 4s steps with a 1s overlap and a final remainder', async () => {
  const sizes = [];
  const provider = new WhisperProvider({ transcribe: async (wav) => { sizes.push((wav.length - 44) / 32000); return { text: 'ok', words: [word('ok', 1200, 1500)] }; } });
  provider.start();
  for (let i = 0; i < 9; i += 1) provider.sendAudio(second());
  const segments = await provider.stop();
  assert.deepEqual(sizes, [4, 5, 2]);
  assert.ok(segments.length > 0 && segments[0].words.length === 3);
});

test('when the primary fails, the backup gets all the audio', async () => {
  const heard = { sarvam: 0, whisper: 0 };
  let primary;
  const fake = (name) => class extends TranscriptionProvider {
    constructor(o) { super(name, o); if (name === 'sarvam') primary = this; }
    start() {}
    sendAudio(c) { heard[name] += c.length; }
    async stop() { return [{ text: `${name} text`, final: true }]; }
  };
  const session = createSession({ available: { sarvam: true, whisper: true }, providers: { sarvam: fake('sarvam'), whisper: fake('whisper') } });
  session.start();
  session.sendAudio(second());
  primary.fail('boom');
  session.sendAudio(second());
  const [result] = await session.stop();
  assert.equal(heard.whisper, 32000);
  assert.equal(result.provider, 'whisper');
});

test('with no working stream the whole recording is sent again', async () => {
  class Broken extends TranscriptionProvider {
    constructor(o) { super('sarvam', o); }
    start() { this.fail('down'); }
    sendAudio() {}
    async stop() { return []; }
  }
  const calls = [];
  const session = createSession({
    providers: { sarvam: Broken },
    post: async (name, wav) => { calls.push([name, wav.length]); return { text: 'hello', words: [] }; },
  });
  session.start();
  session.sendAudio(second());
  const [result] = await session.stop();
  assert.deepEqual(calls, [['sarvam', 32044]]);
  assert.equal(result.fullText, 'hello');
});

test('server: stream relay, REST call, key handling and origin check', async (t) => {
  const upstream = new WebSocketServer({ port: 0 });
  await once(upstream, 'listening');
  const got = [];
  let url; let key;
  upstream.on('connection', (socket, req) => {
    url = req.url; key = req.headers['api-subscription-key'];
    socket.send(JSON.stringify({ event: 'session.begin', request_id: 'x' }));
    socket.on('message', (data) => {
      const message = JSON.parse(data);
      got.push(message.event);
      if (message.event === 'end') { socket.send(JSON.stringify({ event: 'session.end' })); socket.close(1000); }
    });
  });
  let form;
  const server = createApp({
    env: { SARVAM_API_KEY: 'secret' },
    sarvamWsUrl: `ws://127.0.0.1:${upstream.address().port}/`,
    fetchImpl: async (_u, options) => { form = options.body; return Response.json({ transcript: 'नमस्ते', words: [{ text: 'नमस्ते', start: 0, end: 0.5 }] }); },
  });
  const port = await listen(server);
  t.after(() => { server.close(); upstream.close(); });

  const client = new WebSocket(`ws://127.0.0.1:${port}/stream`);
  const messages = [];
  client.on('message', (d) => messages.push(JSON.parse(d).event));
  await once(client, 'open');
  client.send(Buffer.alloc(3200));
  client.send(JSON.stringify({ event: 'end' }));
  await once(client, 'close');
  assert.equal(key, 'secret');
  assert.match(url, /model=saaras%3Av4.*mode=codemix/);
  assert.deepEqual(messages, ['session.begin', 'session.end']);
  assert.deepEqual([got[0], got.at(-2), got.at(-1)], ['audio_input', 'flush', 'end']);

  const base = `http://127.0.0.1:${port}`;
  const send = (headers, provider = 'sarvam') => fetch(`${base}/transcribe?provider=${provider}`, { method: 'POST', headers: { 'Content-Type': 'audio/wav', ...headers }, body: pcmToWav(second()) });
  const ok = await (await send({})).json();
  assert.deepEqual(ok.words, [{ word: 'नमस्ते', startMs: 0, endMs: 500 }]);
  assert.equal(form.get('mode'), 'codemix');
  assert.equal((await send({}, 'whisper')).status, 503);
  assert.equal((await send({ Origin: 'https://elsewhere.example' })).status, 403);
  assert.deepEqual(await (await fetch(`${base}/health`)).json(), { sarvam: true, whisper: false });
});

test('quick mode shows the live words at once and uploads the audio behind them', async () => {
  class Live extends TranscriptionProvider {
    constructor(o) { super('sarvam', o); }
    start() {}
    sendAudio() {}
    async stop() { return [{ text: 'I am Vibha', final: true }]; }
  }
  let release;
  const reconcile = () => new Promise((resolve) => { release = resolve; });
  const session = createSession({ providers: { sarvam: Live }, reconcile, quick: true });
  session.start();
  session.sendAudio(second());
  const [shown] = await session.stop(); // returns before the upload finishes
  assert.equal(shown.fullText, 'I am Vibha');
  release({ status: 'ok', recording_id: 'r1', transcription_metadata: {} });
  assert.equal((await shown.upload).recording_id, 'r1');
});
