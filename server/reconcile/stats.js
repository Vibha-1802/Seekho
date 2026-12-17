// How far the two transcripts agree. Agreement is not accuracy: both can be wrong.
import { distance } from './align.js';
import { sameWord } from './normalize.js';

export function agreementStats(sarvamTokens, whisperTokens, aligned, spanCount) {
  const both = sarvamTokens.length && whisperTokens.length;
  const longest = Math.max(sarvamTokens.length, whisperTokens.length);
  const n = (test) => aligned.filter(test).length;
  return {
    // Undefined (null) unless both engines produced words.
    agreement: both ? Number((1 - distance(sarvamTokens, whisperTokens, sameWord) / longest).toFixed(4)) : null,
    matches: n((t) => t.agreement === 'match'),
    substitutions: n((t) => t.types.includes('substitution')),
    insertions: n((t) => t.types.includes('insertion')), // only Whisper has the word
    deletions: n((t) => t.types.includes('deletion')), // only Sarvam has the word
    disputedSegments: spanCount,
    recoveredWords: n((t) => t.selected && !t.sarvam),
    unresolved: n((t) => t.uncertain),
  };
}
