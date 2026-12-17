// The two speech engines, chosen by configuration.
import { sarvamTranscribe, whisperTranscribe } from './providers.js';
import { durationMs, slice } from './reconcile/audio.js';

const SARVAM_REST_MS = 29_900; // the REST endpoint takes under 30 seconds

export function createEngines(env, fetchImpl) {
  const sarvamKey = env.SARVAM_API_KEY?.trim();
  const openaiKey = env.OPENAI_API_KEY?.trim();
  const backend = env.WHISPER_BACKEND || 'local';
  const localUrl = env.WHISPER_URL || `http://127.0.0.1:${env.WHISPER_PORT || 8790}`;
  const language = env.SARVAM_STT_LANGUAGE || 'hi-IN';
  // "verbatim" keeps fillers and spoken forms; the live stream stays on codemix.
  const finalMode = env.SARVAM_FINAL_MODE || 'verbatim';

  const sarvam = sarvamKey
    ? (wav) => sarvamTranscribe(durationMs(wav) > SARVAM_REST_MS ? slice(wav, 0, SARVAM_REST_MS) : wav, { apiKey: sarvamKey, language, mode: finalMode, fetchImpl })
    : null;

  async function local(wav) {
    const response = await fetchImpl(`${localUrl}/transcribe`, {
      method: 'POST',
      headers: { 'Content-Type': 'audio/wav' },
      body: wav,
      signal: AbortSignal.timeout(Number(env.WHISPER_TIMEOUT_MS) || 90_000),
    });
    if (!response.ok) throw new Error(`Local Whisper: HTTP ${response.status}`);
    return response.json();
  }

  const openai = openaiKey
    ? (wav) => whisperTranscribe(wav, { apiKey: openaiKey, model: env.OPENAI_WHISPER_MODEL || 'whisper-1', language: env.WHISPER_LANGUAGE || '', fetchImpl })
    : null;

  /** The Whisper engine if it can be used right now, else null. */
  async function whisper() {
    if (backend === 'openai') return openai;
    try {
      const response = await fetchImpl(`${localUrl}/health`, { signal: AbortSignal.timeout(1500) });
      return response.ok && (await response.json()).ready ? local : null;
    } catch {
      return null;
    }
  }

  const config = JSON.stringify([language, finalMode, backend, env.WHISPER_MODEL, env.WHISPER_LANGUAGE, env.WHISPER_BEAM]);
  return { sarvam, whisper, config };
}
