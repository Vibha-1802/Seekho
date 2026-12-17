// The structured result that later analysis modules will consume.
const FIELDS = {
  recording_id: 'string',
  audio_duration_ms: 'number',
  status: 'string', // ok | empty | silent | failed
  cross_verified: 'boolean',
  raw_sarvam_transcript: 'string?',
  raw_whisper_transcript: 'string?',
  reconciled_transcript: 'string',
  learner_confirmed_transcript: 'string?',
  aligned_tokens: 'array',
  disputed_segments: 'array',
  unresolved_segments: 'array',
  provider_segments: 'object',
  provider_words: 'object',
  agreement_statistics: 'object',
  transcription_metadata: 'object',
};
const TOKEN_FIELDS = ['sarvam', 'whisper', 'selected', 'startMs', 'endMs', 'source', 'agreement', 'confidence', 'status', 'reason', 'uncertain'];

/** Returns a list of problems; empty when the result is well formed. */
export function validateResult(result) {
  const problems = Object.entries(FIELDS).flatMap(([name, type]) => {
    const value = result?.[name];
    if (type.endsWith('?') && value === null) return [];
    const base = type.replace('?', '');
    const ok = base === 'array' ? Array.isArray(value) : typeof value === base && value !== null;
    return ok ? [] : [`${name} should be ${type}`];
  });
  (result?.aligned_tokens ?? []).forEach((token, i) => {
    TOKEN_FIELDS.filter((f) => token[f] === undefined).forEach((f) => problems.push(`aligned_tokens[${i}].${f} is missing`));
  });
  return problems;
}
