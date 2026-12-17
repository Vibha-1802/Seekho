// Express + WebSocket proxy. Audio is held in memory only while it is being
// transcribed. Nothing is written to disk or logged.
import { createServer } from 'node:http';
import { existsSync } from 'node:fs';
import express from 'express';
import { WebSocket, WebSocketServer } from 'ws';
import { createEngines } from './engines.js';
import { SARVAM_WS, sarvamStreamUrl, sarvamTranscribe } from './providers.js';
import { createCache, transcribeRecording } from './reconcile/pipeline.js';

const MAX_STREAM_BYTES = 16000 * 2 * 35; // a little over 30s of 16kHz PCM16
const MAX_STREAMS = 8;

// Browsers always send Origin. Only our own pages may use the keys.
const sameOrigin = (req) => {
  const { origin, host } = req.headers;
  if (!origin) return true;
  try {
    if (new URL(origin).host === host) return true;
    // The dev proxy rewrites Host to 127.0.0.1: allow this computer talking to itself.
    const local = new Set(['localhost', '127.0.0.1', '[::1]']);
    return local.has(new URL(origin).hostname) && local.has(new URL(`http://${host}`).hostname);
  } catch {
    return false;
  }
};

export function createApp({ env = process.env, fetchImpl = fetch, sarvamWsUrl = SARVAM_WS, staticDir } = {}) {
  const keys = { sarvam: env.SARVAM_API_KEY?.trim() };
  const engines = createEngines(env, fetchImpl);
  const cache = createCache();
  const language = env.SARVAM_STT_LANGUAGE || 'hi-IN';
  const app = express();

  app.get('/health', async (_req, res) => res.json({ sarvam: Boolean(keys.sarvam), whisper: Boolean(await engines.whisper()) }));

  const wavBody = express.raw({ type: 'audio/wav', limit: '1.2mb' });
  const sessionOf = (req) => String(req.headers['x-session-id'] ?? 'anon').replace(/[^\w-]/g, '').slice(0, 64);
  const checkAudio = (req, res, next) => {
    if (!sameOrigin(req)) return res.status(403).json({ error: 'Origin not allowed' });
    if (!Buffer.isBuffer(req.body) || req.body.length <= 44) return res.status(400).json({ error: 'Send WAV audio' });
    return next();
  };

  // One engine, one transcript. Used for live Whisper chunks and as a fallback.
  app.post('/transcribe', wavBody, checkAudio, async (req, res) => {
    const provider = req.query.provider === 'whisper' ? 'whisper' : 'sarvam';
    const engine = provider === 'whisper'
      ? await engines.whisper()
      : keys.sarvam && ((wav) => sarvamTranscribe(wav, { apiKey: keys.sarvam, language, fetchImpl }));
    if (!engine) return res.status(503).json({ error: `${provider} is not available` });
    try {
      return res.json(await engine(req.body));
    } catch (error) {
      console.error(`${provider} transcription failed: ${error.message}`);
      return res.status(error.status ?? 502).json({ error: error.message });
    }
  });

  // Both engines, compared and merged.
  app.post('/reconcile', wavBody, checkAudio, async (req, res) => {
    try {
      const result = await transcribeRecording(req.body, {
        engines: { sarvam: engines.sarvam, whisper: await engines.whisper() },
        maxRetries: Math.max(0, Number(env.RECONCILE_MAX_RETRIES ?? 3) || 0),
        cache,
        session: sessionOf(req),
        config: engines.config,
      });
      return res.json(result);
    } catch (error) {
      console.error(`Reconciliation failed: ${error.message}`);
      return res.status(500).json({ error: 'Transcription failed' });
    }
  });

  app.delete('/reconcile', (req, res) => {
    if (!sameOrigin(req)) return res.status(403).end();
    cache.clear(sessionOf(req));
    return res.status(204).end();
  });

  if (staticDir && existsSync(staticDir)) app.use(express.static(staticDir));

  const server = createServer(app);
  const sockets = new WebSocketServer({ noServer: true, maxPayload: 64 * 1024 });

  server.on('upgrade', (req, socket, head) => {
    if (new URL(req.url, 'http://x').pathname !== '/stream' || !sameOrigin(req) || sockets.clients.size >= MAX_STREAMS) {
      return socket.destroy();
    }
    return sockets.handleUpgrade(req, socket, head, relay);
  });

  // Browser sends binary PCM16 and {"event":"end"}. Sarvam's messages go back as they are.
  function relay(client) {
    const fail = (message) => {
      if (client.readyState !== WebSocket.OPEN) return;
      client.send(JSON.stringify({ event: 'error', is_fatal: true, message }));
      client.close();
    };
    if (!keys.sarvam) return fail('No API key for sarvam');

    const upstream = new WebSocket(sarvamStreamUrl(sarvamWsUrl, language), {
      headers: { 'Api-Subscription-Key': keys.sarvam },
      handshakeTimeout: 8000,
    });
    const waiting = [];
    let received = 0;
    const send = (message) => {
      if (upstream.readyState === WebSocket.OPEN) upstream.send(JSON.stringify(message));
      else waiting.push(message);
    };
    const audio = (bytes) => send({ event: 'audio_input', audio: bytes.toString('base64') });
    const limit = setTimeout(() => fail('Stream time limit reached'), 60_000);

    client.on('message', (data, isBinary) => {
      if (isBinary) {
        received += data.length;
        if (received > MAX_STREAM_BYTES) return fail('Too much audio');
        return audio(data);
      }
      if (data.toString().includes('"end"')) {
        // A second of silence lets voice detection close the last sentence.
        for (let i = 0; i < 10; i += 1) audio(Buffer.alloc(3200));
        send({ event: 'flush' });
        send({ event: 'end' });
      }
      return undefined;
    });
    upstream.on('open', () => waiting.splice(0).forEach((m) => upstream.send(JSON.stringify(m))));
    upstream.on('message', (data) => client.readyState === WebSocket.OPEN && client.send(data.toString()));
    upstream.on('error', (error) => {
      console.error(`Sarvam stream failed: ${error.message}`);
      fail(error.message);
    });
    upstream.on('close', (code, reason) => {
      clearTimeout(limit);
      if (code !== 1000 && code !== 1005) fail(`Sarvam closed the stream (${code}) ${reason}`);
      else client.close();
    });
    client.on('close', () => {
      clearTimeout(limit);
      waiting.length = 0;
      if (upstream.readyState === WebSocket.CONNECTING) upstream.terminate();
      else upstream.close();
    });
    return undefined;
  }

  return server;
}
