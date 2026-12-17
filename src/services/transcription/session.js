// One recording's transcription: chooses providers, falls back when one fails
// and builds the structured transcripts. Holds the audio in memory throughout.
import SarvamProvider from './SarvamProvider.js';
import WhisperProvider from './WhisperProvider.js';
import { postAudio } from './api.js';
import { buildTranscript, segmentsFromResult } from './transcript.js';
import { joinPcm, pcmToWav, SAMPLE_RATE } from '../audio/wav.js';

export const PROVIDERS = { sarvam: SarvamProvider, whisper: WhisperProvider };
const other = (name) => (name === 'sarvam' ? 'whisper' : 'sarvam');

export function createSession({
  mode = 'sarvam',
  available = { sarvam: true, whisper: false },
  providers = PROVIDERS,
  post = postAudio,
  onUpdate = () => {},
  log = () => {},
} = {}) {
  const recordingId = globalThis.crypto?.randomUUID?.() ?? `rec-${Date.now()}`;
  const chunks = [];
  const live = []; // { name, provider, segments }
  let stopped = false;

  const publish = () => onUpdate(live.map((l) => ({ provider: l.name, segments: l.segments })));

  function add(name) {
    const entry = { name, segments: [] };
    entry.provider = new providers[name]({ log, onError: () => fallBack(name) });
    const update = (segments) => {
      entry.segments = segments;
      publish();
    };
    entry.provider.onPartial(update);
    entry.provider.onFinal(update);
    live.push(entry);
    entry.provider.start();
    // A provider that joins late first gets everything said so far.
    if (chunks.length) entry.provider.sendAudio(joinPcm(chunks));
    return entry;
  }

  function fallBack(failedName) {
    const backup = other(failedName);
    if (mode === 'compare' || stopped || !available[backup] || live.some((l) => l.name === backup)) return;
    log(`switching from ${failedName} to ${backup}`);
    add(backup);
  }

  /** Transcribe the whole recording again, trying each configured provider. */
  async function transcribeFile(names) {
    const samples = joinPcm(chunks);
    const durationMs = Math.round((samples.length / SAMPLE_RATE) * 1000);
    for (const name of names.filter((n) => available[n])) {
      try {
        const sentAt = Date.now();
        const result = await post(name, pcmToWav(samples));
        log(`${name} full recording took ${Date.now() - sentAt}ms`);
        const segments = segmentsFromResult(result, durationMs);
        if (segments.length) {
          return buildTranscript(name, segments, { audioDurationMs: durationMs, recordingId });
        }
      } catch (error) {
        log(`${name} full recording failed: ${error.message}`);
      }
    }
    return null;
  }

  const first = mode === 'compare' ? ['sarvam', 'whisper'] : [mode];

  return {
    recordingId,
    start() {
      const usable = first.filter((n) => available[n]);
      if (usable.length) usable.forEach(add);
      else if (available[other(mode)]) add(other(mode));
    },
    sendAudio(chunk) {
      chunks.push(chunk);
      live.forEach((l) => l.provider.sendAudio(chunk));
    },
    async stop() {
      stopped = true;
      const audioDurationMs = Math.round((joinPcm(chunks).length / SAMPLE_RATE) * 1000);
      const results = await Promise.all(live.map(async (l) => ({
        ...l,
        segments: await l.provider.stop(),
      })));
      const build = (r) => buildTranscript(r.name, r.segments, { audioDurationMs, recordingId });

      if (mode === 'compare') return results.map(build);

      // The last provider to join is the one that did not fail.
      const good = results.filter((r) => !r.provider.failed && r.segments.length).at(-1);
      if (good) return [build(good)];

      const again = await transcribeFile([mode, other(mode)]);
      if (again) return [again];

      const partial = results.filter((r) => r.segments.length).at(-1);
      // Partial words are better than none, and the review screen offers a retry.
      return [{ ...build(partial ?? { name: mode, segments: [] }), incomplete: true }];
    },
    retry: () => transcribeFile([mode === 'whisper' ? 'whisper' : 'sarvam', mode === 'whisper' ? 'sarvam' : 'whisper']),
    abort() {
      stopped = true;
      live.forEach((l) => l.provider.abort());
      chunks.length = 0;
    },
  };
}
