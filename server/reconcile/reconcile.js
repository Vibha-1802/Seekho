/**
 * Decides, word by word, what the learner most likely said. It never looks at
 * grammar. Evidence used, in order:
 *   1. the two independent full-recording transcripts
 *   2. both engines' transcripts of a short clip around a disagreement
 *   3. Whisper's own word probability (Sarvam returns none)
 *   4. whether there is sound at the claimed time
 * All thresholds are heuristics and have not been validated on labelled audio.
 */
import { align } from './align.js';
import { describe, sameWord, tokenize } from './normalize.js';

export const DEFAULT_THRESHOLDS = { strong: 0.85, weak: 0.35, clearVotes: 2, timeGapMs: 300 };

/** Provider result to word list. Times are kept only when the provider gave them. */
export function toTokens(result) {
  if (!result) return [];
  const words = result.words?.length ? result.words : tokenize(result.text).map((word) => ({ word }));
  return words
    .filter((w) => tokenize(w.word).length)
    .map((w) => ({
      text: w.word.trim(),
      startMs: w.startMs ?? null,
      endMs: w.endMs ?? null,
      probability: w.probability ?? null,
      ...describe(w.word),
    }));
}

const agreed = ({ a, b }) => Boolean(a && b && sameWord(a, b));

/** Disagreement labels for one aligned pair. */
export function classify(pair, previous, next, thresholds = DEFAULT_THRESHOLDS) {
  const { a, b } = pair;
  const types = [];
  if (a && b) {
    if (!sameWord(a, b)) {
      types.push('substitution');
      if (a.script !== b.script) types.push('language');
    } else if (a.script !== b.script) types.push('script');
    if (a.startMs != null && b.startMs != null && Math.abs(a.startMs - b.startMs) > thresholds.timeGapMs) types.push('timestamp');
  } else {
    const only = a ?? b;
    types.push(a ? 'deletion' : 'insertion');
    const neighbours = [previous, next].flatMap((p) => [p?.a, p?.b]).filter(Boolean);
    if (neighbours.some((n) => sameWord(n, only))) types.push('repetition');
    // A short grammar word present on one side only may be one model tidying speech.
    if (/^(am|is|are|was|were|a|an|the|to|of|in|on|at|did|do|does|have|has)$/.test(only.key)) types.push('possible_grammar_normalisation');
  }
  if ((a?.filler || b?.filler) && !(a && b && sameWord(a, b))) types.push('filler');
  return types;
}

/** Group neighbouring disagreements so one clip can settle them together. */
export function disputedSpans(pairs, totalMs, padMs = 1000) {
  const spans = [];
  pairs.forEach((pair, index) => {
    if (agreed(pair)) return;
    const last = spans.at(-1);
    if (last && index - last.indexes.at(-1) <= 2) last.indexes.push(index);
    else spans.push({ indexes: [index] });
  });
  return spans.map((span) => {
    const around = pairs.slice(Math.max(0, span.indexes[0] - 1), span.indexes.at(-1) + 2)
      .flatMap((p) => [p.a, p.b]).filter((t) => t?.startMs != null);
    const startMs = around.length ? Math.max(0, Math.min(...around.map((t) => t.startMs)) - padMs) : null;
    const endMs = around.length ? Math.min(totalMs, Math.max(...around.map((t) => t.endMs)) + padMs) : null;
    const weight = span.indexes.some((i) => pairs[i].a && pairs[i].b) ? 2 : 1;
    return { ...span, startMs, endMs, weight };
  });
}

/**
 * Does a clip transcript contain `candidate` between the words around it?
 * Returns true, false (context found, word not there) or null (cannot tell).
 */
export function clipSupports(clipTokens, candidate, before, after) {
  const at = (word) => (word ? clipTokens.findIndex((t) => sameWord(t, word)) : -1);
  const left = at(before);
  const right = after ? clipTokens.findIndex((t, i) => i > left && sameWord(t, after)) : -1;
  if (left < 0 && right < 0) return null;
  const from = left >= 0 ? left + 1 : Math.max(0, right - 2);
  const to = right >= 0 ? right : Math.min(clipTokens.length, from + 2);
  return clipTokens.slice(from, to).some((t) => sameWord(t, candidate));
}

const votesFor = (clips, candidate, before, after) =>
  clips.map((tokens) => clipSupports(tokens, candidate, before, after));

const count = (votes, value) => votes.filter((v) => v === value).length;

function decide(pair, clips, context, soundAt, thresholds) {
  const { a, b } = pair;
  const { before, after } = context;
  // Word times are approximate, so look a little either side.
  const sound = (t) => soundAt(t.startMs === null ? null : t.startMs - 150, t.endMs === null ? null : t.endMs + 150);

  if (a && b && sameWord(a, b)) {
    const doubtful = b.probability != null && b.probability < thresholds.weak && sound(b) === false;
    return doubtful
      ? { selected: a.text, source: 'both', status: 'uncertain', reason: 'Both agree, but Whisper is unsure and the audio there is silent', options: [a.text] }
      : { selected: a.text, source: 'both', status: 'agreed', reason: 'Both engines heard the same word' };
  }

  if (a && b) {
    // The full recording gives each side one vote; each clip may add one.
    const forA = 1 + count(votesFor(clips, a, before, after), true);
    const forB = 1 + count(votesFor(clips, b, before, after), true);
    if (Math.abs(forA - forB) >= thresholds.clearVotes) {
      const winner = forA > forB ? a : b;
      return { selected: winner.text, source: forA > forB ? 'sarvam' : 'whisper', status: 'resolved', reason: `Clip re-check: ${Math.max(forA, forB)} transcripts against ${Math.min(forA, forB)}` };
    }
    // A filler against a real word is where models most often disagree wrongly,
    // so probability alone is never enough there.
    if (!a.filler && !b.filler && b.probability >= thresholds.strong && forB >= forA) {
      return { selected: b.text, source: 'whisper', status: 'resolved', reason: `Whisper word probability ${b.probability}` };
    }
    const preferB = forB > forA || (forB === forA && b.probability >= thresholds.strong);
    return { selected: preferB ? b.text : a.text, source: preferB ? 'whisper' : 'sarvam', status: 'uncertain', reason: 'Not enough evidence to choose', options: [a.text, b.text] };
  }

  const only = a ?? b;
  const source = a ? 'sarvam' : 'whisper';
  const votes = votesFor(clips, only, before, after);
  const yes = count(votes, true);
  const no = count(votes, false);
  if (sound(only) === false) {
    return { selected: '', source: null, status: 'rejected', reason: 'No sound at the time claimed for this word' };
  }
  if (yes > no && yes > 0) {
    return { selected: only.text, source, status: 'recovered', reason: `Clip re-check found it (${yes} of ${votes.length})` };
  }
  if (no >= 2 && yes === 0) {
    return { selected: '', source: null, status: 'rejected', reason: 'Neither engine heard it again in the clip' };
  }
  if (!only.filler && only.probability >= thresholds.strong && no === 0) {
    return { selected: only.text, source, status: 'recovered', reason: `Whisper word probability ${only.probability}, with sound at that time` };
  }
  return { selected: '', source: null, status: 'uncertain', reason: 'Only one engine heard it', options: [only.text, ''] };
}

/**
 * sarvam / whisper: provider results, or null if that provider failed.
 * clips: per span index, a list of token lists from re-transcribing the clip.
 */
export function reconcile({ sarvam, whisper, pairs, spans = [], clips = [], soundAt = () => null, thresholds = DEFAULT_THRESHOLDS }) {
  const single = !sarvam || !whisper;
  const clipsFor = (index) => {
    const span = spans.findIndex((s) => s.indexes.includes(index));
    return span < 0 ? [] : clips[span] ?? [];
  };
  const nearest = (from, step) => {
    for (let i = from + step; pairs[i]; i += step) if (agreed(pairs[i])) return pairs[i].a;
    return null;
  };

  const tokens = pairs.map((pair, index) => {
    const { a, b } = pair;
    const timed = b?.startMs != null ? b : a;
    const decision = single
      ? { selected: (a ?? b).text, source: a ? 'sarvam' : 'whisper', status: 'single_source', reason: 'Only one engine was available, so this is not cross-checked' }
      : decide(pair, clipsFor(index), { before: nearest(index, -1), after: nearest(index, 1) }, soundAt, thresholds);
    const types = single ? [] : classify(pair, pairs[index - 1], pairs[index + 1], thresholds);
    return {
      index,
      sarvam: a?.text ?? null,
      whisper: b?.text ?? null,
      selected: decision.selected,
      startMs: timed?.startMs ?? null,
      endMs: timed?.endMs ?? null,
      timestampSource: timed?.startMs != null ? (timed === b ? 'whisper' : 'sarvam') : null,
      source: decision.source,
      agreement: agreed(pair) ? 'match' : single ? 'unverified' : 'mismatch',
      types,
      confidence: { sarvam: null, whisper: b?.probability ?? null },
      status: decision.status,
      reason: decision.reason,
      uncertain: decision.status === 'uncertain',
      ...(decision.options ? { options: decision.options } : {}),
    };
  });

  // A word added from the other engine must not land after a full stop.
  const kept = tokens.filter((t) => t.selected);
  kept.forEach((token, i) => {
    if (kept[i + 1] && kept[i + 1].sarvam === null) token.selected = token.selected.replace(/[.?!,।]+$/u, '');
  });
  return tokens;
}

export { align };
