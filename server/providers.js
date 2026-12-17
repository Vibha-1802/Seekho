// Calls to Sarvam and OpenAI. Keys stay here, on the server.
const SARVAM_REST = 'https://api.sarvam.ai/speech-to-text';
const OPENAI_REST = 'https://api.openai.com/v1/audio/transcriptions';
export const SARVAM_WS = 'wss://api.sarvam.ai/speech-to-text-realtime/ws';

// Shows the style we want (both scripts) without content that could leak into
// a transcript of a quiet recording.
const WHISPER_PROMPT = 'Hinglish. हाँ, so, मतलब, actually, ठीक है।';

const ms = (seconds) => Math.round((seconds ?? 0) * 1000);
// Missing times stay null; they are never filled in with zero.
const at = (seconds) => (seconds === undefined || seconds === null ? null : ms(seconds));
const toWord = (w) => ({ word: w.text ?? w.word, startMs: at(w.start), endMs: at(w.end) });

export function sarvamStreamUrl(base, language) {
  const query = new URLSearchParams({
    model: 'saaras:v4',
    language_code: language,
    mode: 'codemix',
    stream_type: 'balanced',
    encoding: 'linear16',
    sample_rate: '16000',
    silence_duration_ms: '600',
    return_timestamps: 'true',
  });
  return `${base}?${query}`;
}

async function post(url, headers, form, fetchImpl) {
  const response = await fetchImpl(url, { method: 'POST', headers, body: form, signal: AbortSignal.timeout(20_000) });
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}: ${(await response.text()).slice(0, 200)}`);
    error.status = 502;
    throw error;
  }
  return response.json();
}

const wavForm = (wav) => {
  const form = new FormData();
  form.append('file', new Blob([wav], { type: 'audio/wav' }), 'speech.wav');
  return form;
};

/** Returns { text, words, segments } with times in milliseconds. */
export async function sarvamTranscribe(wav, { apiKey, language, mode = 'codemix', fetchImpl }) {
  const form = wavForm(wav);
  form.append('model', 'saaras:v4');
  form.append('mode', mode);
  form.append('language_code', language);
  form.append('timestamp_granularity', 'word');
  const data = await post(SARVAM_REST, { 'api-subscription-key': apiKey }, form, fetchImpl);
  return { text: data.transcript ?? '', words: (data.words ?? []).map(toWord), segments: [] };
}

export async function whisperTranscribe(wav, { apiKey, model, language, fetchImpl }) {
  const form = wavForm(wav);
  form.append('model', model);
  if (language) form.append('language', language);
  form.append('prompt', WHISPER_PROMPT);
  // Only whisper-1 returns timestamps.
  if (model === 'whisper-1') {
    form.append('response_format', 'verbose_json');
    form.append('timestamp_granularities[]', 'word');
    form.append('timestamp_granularities[]', 'segment');
  }
  const data = await post(OPENAI_REST, { Authorization: `Bearer ${apiKey}` }, form, fetchImpl);
  return {
    text: (data.text ?? '').trim(),
    words: (data.words ?? []).map(toWord),
    segments: (data.segments ?? []).map((s) => ({ text: s.text.trim(), startMs: ms(s.start), endMs: ms(s.end) })),
    language: data.language,
  };
}
