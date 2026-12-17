// Express + WebSocket proxy. Audio is held in memory only while it is being
// transcribed. Nothing is written to disk or logged.
import { createServer } from 'node:http';
import { existsSync } from 'node:fs';
import express from 'express';
import { WebSocket, WebSocketServer } from 'ws';
import { SARVAM_WS, sarvamStreamUrl, sarvamTranscribe, whisperTranscribe } from './providers.js';

const MAX_STREAM_BYTES = 16000 * 2 * 35; // a little over 30s of 16kHz PCM16
const MAX_STREAMS = 8;

// Browsers always send Origin. Only our own pages may use the keys.
const sameOrigin = (req) => {
  const { origin, host } = req.headers;
  if (!origin) return true;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
};

export function createApp({ env = process.env, fetchImpl = fetch, sarvamWsUrl = SARVAM_WS, staticDir } = {}) {
  const keys = { sarvam: env.SARVAM_API_KEY?.trim(), whisper: env.OPENAI_API_KEY?.trim() };
  const language = env.SARVAM_STT_LANGUAGE || 'hi-IN';
  const app = express();

  app.get('/health', (_req, res) => res.json({ sarvam: Boolean(keys.sarvam), whisper: Boolean(keys.whisper) }));

  app.post('/transcribe', express.raw({ type: 'audio/wav', limit: '1.2mb' }), async (req, res) => {
    const provider = req.query.provider === 'whisper' ? 'whisper' : 'sarvam';
    if (!sameOrigin(req)) return res.status(403).json({ error: 'Origin not allowed' });
    if (!Buffer.isBuffer(req.body) || !req.body.length) return res.status(400).json({ error: 'Send WAV audio' });
    if (!keys[provider]) return res.status(503).json({ error: `No API key for ${provider}` });
    try {
      const options = { apiKey: keys[provider], fetchImpl };
      const result = provider === 'whisper'
        ? await whisperTranscribe(req.body, {
          ...options,
          model: env.WHISPER_MODEL || 'whisper-1',
          language: env.WHISPER_LANGUAGE ?? 'hi',
        })
        : await sarvamTranscribe(req.body, { ...options, language });
      return res.json(result);
    } catch (error) {
      console.error(`${provider} transcription failed: ${error.message}`);
      return res.status(error.status ?? 502).json({ error: error.message });
    }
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
