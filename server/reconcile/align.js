// Needleman-Wunsch alignment of two word lists, with word times as a hint.
import { sameWord } from './normalize.js';

const GAP = 1;
const NEAR_MS = 600;

function cost(a, b) {
  const timed = a.startMs != null && b.startMs != null;
  const apart = timed ? Math.abs((a.startMs + a.endMs) - (b.startMs + b.endMs)) / 2 : 0;
  const penalty = timed && apart > NEAR_MS ? Math.min(1, apart / 3000) : 0;
  if (sameWord(a, b)) return penalty;
  // Words that sound alike, or happen at the same moment, pair up before others.
  const alike = a.key[0] === b.key[0] || a.key.at(-1) === b.key.at(-1);
  return 1.5 - (alike ? 0.2 : 0) - (timed && apart < 250 ? 0.1 : 0) + penalty;
}

/** Returns [{ a, b }] pairs; a or b is null where only one side has a word. */
export function align(first, second) {
  const table = Array.from({ length: first.length + 1 }, () => new Array(second.length + 1).fill(0));
  for (let i = 1; i <= first.length; i += 1) table[i][0] = i * GAP;
  for (let j = 1; j <= second.length; j += 1) table[0][j] = j * GAP;
  for (let i = 1; i <= first.length; i += 1) {
    for (let j = 1; j <= second.length; j += 1) {
      table[i][j] = Math.min(
        table[i - 1][j - 1] + cost(first[i - 1], second[j - 1]),
        table[i - 1][j] + GAP,
        table[i][j - 1] + GAP,
      );
    }
  }
  const pairs = [];
  let i = first.length;
  let j = second.length;
  while (i || j) {
    if (i && j && Math.abs(table[i][j] - table[i - 1][j - 1] - cost(first[i - 1], second[j - 1])) < 1e-9) {
      pairs.push({ a: first[--i], b: second[--j] });
    } else if (i && Math.abs(table[i][j] - table[i - 1][j] - GAP) < 1e-9) {
      pairs.push({ a: first[--i], b: null });
    } else {
      pairs.push({ a: null, b: second[--j] });
    }
  }
  return pairs.reverse();
}

/** Plain edit distance between two sequences. */
export function distance(a, b, same = (x, y) => x === y) {
  let row = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i += 1) {
    const next = [i];
    for (let j = 1; j <= b.length; j += 1) {
      next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (same(a[i - 1], b[j - 1]) ? 0 : 1));
    }
    row = next;
  }
  return row[b.length];
}
