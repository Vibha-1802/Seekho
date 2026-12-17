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
  reconcile = null, // compares both engines on the whole recording after Done
  quick = false, // show the live words at once and send the audio in the background
  streamQuery = {}, // who is recording, so the server can start feedback as soon as the stream ends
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
    entry.provider = new providers[name]({ log, onError: () => fallBack(name), query: streamQuery });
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

  /** The cross-checked transcript, or null to fall back to the live words. */
  async function reconciled(audioDurationMs) {
    try {
      const result = await reconcile(pcmToWav(joinPcm(chunks)));
      log(`reconciled in ${result.transcription_metadata.totalProcessingMs}ms, cross-checked: ${result.cross_verified}`);
      if (result.status === 'silent') {
        return { ...buildTranscript('reconciled', [], { audioDurationMs, recordingId }), result };
      }
      if (result.status !== 'ok') {
        const why = Object.entries(result.transcription_metadata?.providers ?? {}).map(([name, p]) => `${name}: ${p.status}${p.error ? ` (${p.error})` : ''}`);
        log(`reconciliation ${result.status}. ${why.join('; ')}`);
        return null;
      }
      const tokens = result.aligned_tokens.filter((t) => t.selected);
      const words = tokens.filter((t) => t.startMs !== null).map((t) => ({ word: t.selected, startMs: t.startMs, endMs: t.endMs }));
      const segment = {
        text: result.reconciled_transcript,
        startMs: words[0]?.startMs ?? null,
        endMs: words.at(-1)?.endMs ?? null,
        words,
      };
      return { ...buildTranscript('reconciled', [segment], { audioDurationMs, recordingId }), result };
    } catch (error) {
      log(`reconciliation failed: ${error.message}`);
      return null;
    }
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

      const heard = results.filter((r) => !r.provider.failed && r.segments.length).at(-1);
      if (reconcile && quick && heard) {
        // No waiting: the words she saw are the transcript. The audio goes to the server
        // for pauses and timings while she reads them.
        const send = () => reconcile(pcmToWav(joinPcm(chunks))).then((result) => {
          log(`audio saved in ${result.transcription_metadata?.totalProcessingMs}ms (${result.status})`);
          return result.status === 'ok' || result.status === 'silent' ? result : null;
        }).catch((error) => {
          log(`audio upload failed: ${error.message}`);
          return null;
        });
        // The server already has the audio from the live stream and started feedback when it ended,
        // so nothing is uploaded. If that copy is missing, the upload is the fallback.
        const streamId = heard.provider.streamId;
        if (streamId) log(`feedback started on the server with the stream (${streamId.slice(0, 15)}…)`);
        const upload = streamId ? Promise.resolve({ status: 'ok', recording_id: streamId, fallback: send }) : send();
        return [{ ...build(heard), upload }];
      }

      if (reconcile) {
        const merged = await reconciled(audioDurationMs);
        if (merged) return [merged];
      }

      // The last provider to join is the one that did not fail.
      const good = results.filter((r) => !r.provider.failed && r.segments.length).at(-1);
      if (good) return [build(good)];

      const again = await transcribeFile([mode, other(mode)]);
      if (again) return [again];

      const partial = results.filter((r) => r.segments.length).at(-1);
      // Partial words are better than none, and the review screen offers a retry.
      return [{ ...build(partial ?? { name: mode, segments: [] }), incomplete: true }];
    },
    async retry() {
      const length = Math.round((joinPcm(chunks).length / SAMPLE_RATE) * 1000);
      const merged = reconcile && mode !== 'compare' && await reconciled(length);
      return merged || transcribeFile([mode === 'whisper' ? 'whisper' : 'sarvam', mode === 'whisper' ? 'sarvam' : 'whisper']);
    },
    abort() {
      stopped = true;
      live.forEach((l) => l.provider.abort());
      chunks.length = 0;
    },
  };
}
