import data from '../data/characters.json' with { type: 'json' };

const BLOCKED = new RegExp(`\\b(${data.blockedWords.join('|')})\\b`, 'i');
const SCORE = /\d+\s*(\/\s*\d+|%|out of\s+\d+)/i;
// Quotes may contain apostrophes (I'm, don't), so a closing quote is one that
// is not followed by a letter.
const FIX = /\btry\s+['‘"“](.+?)['’"”](?![A-Za-z])\s+instead of\s+['‘"“](.+?)['’"”](?![A-Za-z])/i;

export const isSafe = (text) => !BLOCKED.test(text) && !SCORE.test(text);

/** Split a base message into one strength and at most one fix. */
export function parseMessage(baseMessage = '') {
  const match = baseMessage.match(FIX);
  const before = match ? baseMessage.slice(0, match.index) : baseMessage;
  const strength = before
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    // Unsafe sentences and other "try" advice never become the strength.
    .filter((s) => s && isSafe(s) && !/^(try|but)\b/i.test(s))
    .join(' ');
  const fix = match && isSafe(`${match[1]} . ${match[2]}`)
    ? { better: match[1], yours: match[2] }
    : null;
  return { strength, fix };
}

/**
 * Reword a base message for one character and tone.
 * Always returns the strength first, then at most one "try this" line.
 */
export function getFeedback(characterId, tone, baseMessage) {
  const character = data.characters.find((c) => c.id === characterId) ?? data.characters[0];
  const voice = character.tones[tone] ?? character.tones.gentle;
  const { strength, fix } = parseMessage(baseMessage);

  const praise = `${voice.opener} ${strength || character.defaultStrength}`;
  // Function replacers keep "$" in the learner's words from being interpreted.
  const tryText = fix
    ? voice.try.replace('{better}', () => fix.better).replace('{yours}', () => fix.yours)
    : '';
  const closer = voice.closer;

  return { praise, tryText, closer, text: [praise, tryText, closer].filter(Boolean).join(' ') };
}
