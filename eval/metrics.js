/**
 * WER and CER against a human-written reference.
 * WER = (substitutions + deletions + insertions) / words in the reference.
 * Normalisation: case and punctuation are ignored; Devanagari and Roman
 * spellings of the same word count as equal; fillers, repetitions and grammar
 * mistakes are kept and scored like any other word.
 */
import { align, distance } from '../server/reconcile/align.js';
import { describe, sameWord, tokenize } from '../server/reconcile/normalize.js';

const words = (text) => tokenize(text).map((w) => ({ text: w, ...describe(w) }));

const rate = (found, total) => (total ? found / total : null);

export function score(reference, hypothesis) {
  const ref = words(reference);
  const hyp = words(hypothesis);
  const pairs = align(ref, hyp);
  let substitutions = 0;
  let deletions = 0;
  let insertions = 0;
  for (const { a, b } of pairs) {
    if (a && b) substitutions += sameWord(a, b) ? 0 : 1;
    else if (a) deletions += 1;
    else insertions += 1;
  }
  const recall = (test) => {
    const wanted = pairs.filter((p) => p.a && test(p.a));
    return { found: wanted.filter((p) => p.b && sameWord(p.a, p.b)).length, total: wanted.length };
  };
  const refChars = [...ref.map((t) => t.key).join(' ')];
  return {
    substitutions, deletions, insertions,
    referenceWords: ref.length,
    charEdits: distance(refChars, [...hyp.map((t) => t.key).join(' ')]),
    referenceChars: refChars.length,
    english: recall((t) => t.script === 'latin' && !t.filler),
    hindi: recall((t) => t.script === 'devanagari' && !t.filler),
    fillers: recall((t) => t.filler),
  };
}

/** Total several score() results and turn them into rates. */
export function summarise(scores) {
  const sum = (get) => scores.reduce((total, s) => total + get(s), 0);
  const recall = (name) => rate(sum((s) => s[name].found), sum((s) => s[name].total));
  return {
    wer: rate(sum((s) => s.substitutions + s.deletions + s.insertions), sum((s) => s.referenceWords)),
    cer: rate(sum((s) => s.charEdits), sum((s) => s.referenceChars)),
    englishWords: recall('english'),
    hindiWords: recall('hindi'),
    fillers: recall('fillers'),
  };
}

/** Share of listed phrases (grammar errors, code-switches) that survive exactly. */
export function phraseSurvival(phrases, hypothesis) {
  const hyp = words(hypothesis);
  const found = phrases.filter((phrase) => {
    const wanted = words(phrase);
    return wanted.length && hyp.some((_, i) => wanted.every((w, j) => hyp[i + j] && sameWord(w, hyp[i + j])));
  });
  return { found: found.length, total: phrases.length };
}
