// The learner's answers about unclear words. Provider outputs are never changed.
export function confirmedText(tokens, answers) {
  return tokens
    .map((t) => (answers[t.index] === undefined ? t.selected : answers[t.index]))
    .filter(Boolean)
    .join(' ');
}
