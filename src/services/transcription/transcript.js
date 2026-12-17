// The stored shape of every transcript. Metrics (later) read only this.
const joinText = (segments) => segments.map((s) => s.text).filter(Boolean).join(' ');

export function buildTranscript(provider, segments, { audioDurationMs, recordingId }) {
  const clean = segments
    .filter((s) => s.text)
    .map(({ text, startMs = null, endMs = null, language, words = [] }) => ({
      text,
      startMs,
      endMs,
      ...(language ? { language } : {}),
      words,
    }));
  return { provider, fullText: joinText(clean), segments: clean, audioDurationMs, recordingId };
}

/** Turn a whole-file result from /transcribe into segments. */
export function segmentsFromResult({ text, words = [], segments = [], language }, durationMs) {
  if (!text) return [];
  if (segments.length) {
    return segments.map((s) => ({
      ...s,
      language,
      words: words.filter((w) => w.startMs >= s.startMs && w.startMs < s.endMs),
    }));
  }
  return [{
    text,
    startMs: words[0]?.startMs ?? 0,
    endMs: words.at(-1)?.endMs ?? durationMs,
    language,
    words,
  }];
}
