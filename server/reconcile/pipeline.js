/**
 * The transcription service. Other modules call transcribeRecording() and read
 * the structured result; see schema.js for its shape.
 */
import { createHash, randomUUID } from 'node:crypto';
import { durationMs, hasSound, isSilent, slice } from './audio.js';
import { align, DEFAULT_THRESHOLDS, disputedSpans, reconcile, toTokens } from './reconcile.js';
import { agreementStats } from './stats.js';

const CACHE_MS = 10 * 60_000;
const CACHE_SIZE = 20;

export function createCache(now = Date.now) {
  const entries = new Map();
  return {
    get(key) {
      const hit = entries.get(key);
      if (!hit || now() - hit.at > CACHE_MS) return entries.delete(key) && undefined;
      return hit.value;
    },
    set(key, value) {
      entries.set(key, { at: now(), value });
      if (entries.size > CACHE_SIZE) entries.delete(entries.keys().next().value);
    },
    /** Remove everything belonging to one browser session. */
    clear(session) {
      for (const key of entries.keys()) if (key.startsWith(`${session}:`)) entries.delete(key);
    },
  };
}

async function timed(engine, wav) {
  if (!engine) return { status: 'unavailable', result: null, ms: null, error: null };
  const started = Date.now();
  try {
    return { status: 'ok', result: await engine(wav), ms: Date.now() - started, error: null };
  } catch (error) {
    return { status: 'failed', result: null, ms: Date.now() - started, error: error.message };
  }
}

/**
 * engines: { sarvam?: (wav) => result, whisper?: (wav) => result }
 * A result is { text, words: [{ word, startMs, endMs, probability? }], segments?, language? }.
 */
export async function transcribeRecording(wav, {
  engines, maxRetries = 3, thresholds = DEFAULT_THRESHOLDS, cache, session = 'anon', config = '',
} = {}) {
  const started = Date.now();
  const key = `${session}:${createHash('sha256').update(wav).update(config).digest('hex')}`;
  const cached = cache?.get(key);
  if (cached) return { ...cached, transcription_metadata: { ...cached.transcription_metadata, cached: true } };

  const total = durationMs(wav);
  const silent = isSilent(wav);
  const skipped = { status: 'skipped', result: null, ms: null, error: null };
  // Models invent words for silence, so a silent recording is never sent.
  const [sarvam, whisper] = silent
    ? [skipped, skipped]
    : await Promise.all([timed(engines.sarvam, wav), timed(engines.whisper, wav)]);

  const a = toTokens(sarvam.result);
  const b = toTokens(whisper.result);
  const pairs = align(a, b);
  const both = sarvam.status === 'ok' && whisper.status === 'ok';
  const spans = both ? disputedSpans(pairs, total) : [];

  // Listen again to the most important disagreements, up to the limit.
  const chosen = spans
    .map((span, i) => ({ span, i }))
    .filter(({ span }) => span.startMs != null)
    .sort((x, y) => y.span.weight - x.span.weight)
    .slice(0, maxRetries);
  const clips = [];
  const rechecks = [];
  await Promise.all(chosen.map(async ({ span, i }) => {
    const clip = slice(wav, span.startMs, span.endMs);
    const heard = await Promise.all([timed(engines.sarvam, clip), timed(engines.whisper, clip)]);
    clips[i] = heard.filter((h) => h.status === 'ok').map((h) => toTokens(h.result));
    rechecks.push({ startMs: span.startMs, endMs: span.endMs, sarvam: heard[0].result?.text ?? null, whisper: heard[1].result?.text ?? null });
  }));

  const aligned = reconcile({
    sarvam: sarvam.result, whisper: whisper.result, pairs, spans, clips, thresholds,
    soundAt: (from, to) => hasSound(wav, from, to),
  });
  const stats = agreementStats(a, b, aligned, spans.length);
  const succeeded = [sarvam, whisper].filter((p) => p.status === 'ok').length;
  const text = aligned.map((t) => t.selected).filter(Boolean).join(' ');
  const provider = ({ status, ms, error, result }) => ({
    status, processingMs: ms, error,
    language: result?.language ?? null,
    languageProbability: result?.languageProbability ?? null,
  });

  const output = {
    recording_id: randomUUID(),
    audio_duration_ms: total,
    status: silent ? 'silent' : succeeded === 0 ? 'failed' : text ? 'ok' : 'empty',
    cross_verified: succeeded === 2,
    raw_sarvam_transcript: sarvam.result?.text ?? null,
    raw_whisper_transcript: whisper.result?.text ?? null,
    reconciled_transcript: text,
    learner_confirmed_transcript: null,
    aligned_tokens: aligned,
    disputed_segments: spans.map((s) => ({ startMs: s.startMs, endMs: s.endMs, tokenIndexes: s.indexes, rechecked: chosen.some((c) => c.span === s) })),
    unresolved_segments: aligned.filter((t) => t.uncertain).map((t) => ({ tokenIndex: t.index, startMs: t.startMs, endMs: t.endMs, options: t.options, selected: t.selected })),
    // Exactly as each provider returned them. Nothing is invented.
    provider_segments: { sarvam: sarvam.result?.segments?.length ? sarvam.result.segments : null, whisper: whisper.result?.segments ?? null },
    provider_words: { sarvam: sarvam.result?.words?.length ? sarvam.result.words : null, whisper: whisper.result?.words?.length ? whisper.result.words : null },
    agreement_statistics: stats,
    transcription_metadata: {
      providers: { sarvam: provider(sarvam), whisper: provider(whisper) },
      rechecks,
      maxRetries,
      totalProcessingMs: Date.now() - started,
      cached: false,
      thresholdsAreHeuristic: true,
    },
  };
  if (succeeded === 2 || silent) cache?.set(key, output); // do not cache a partial failure
  return output;
}
