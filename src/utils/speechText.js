import voices from '../data/voices.json' with { type: 'json' };

// Longest first, so a short phrase never splits a longer one.
const PHRASES = Object.entries(voices.speech).sort((a, b) => b[0].length - a[0].length);

/** Text sent to TTS: Hindi words in Devanagari, English words in Latin script. */
export const toSpeechText = (displayText) =>
  PHRASES.reduce((text, [shown, spoken]) => text.replaceAll(shown, () => spoken), displayText);
