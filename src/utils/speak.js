// Browser voices do not report gender, so match on common voice names.
const VOICE_NAMES = {
  female: /heera|neerja|swara|veena|female|zira|samantha/i,
  male: /ravi|prabhat|madhur|rishi|\bmale\b|david|daniel/i,
};

export const canSpeak = () =>
  typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;

const clamp = (n, min, max) => Math.min(max, Math.max(min, n));

function pickVoice(voices, gender) {
  const english = voices.filter((v) => v.lang.toLowerCase().startsWith('en'));
  const indian = english.filter((v) => /en[-_]in/i.test(v.lang));
  const named = VOICE_NAMES[gender];
  return (named && (indian.find((v) => named.test(v.name)) || english.find((v) => named.test(v.name))))
    || indian[0] || english[0] || null;
}

export function speak(text, character, tone) {
  if (!canSpeak()) return;
  const synth = window.speechSynthesis;
  synth.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  const voice = pickVoice(synth.getVoices(), character.voice.gender);
  if (voice) utterance.voice = voice;
  utterance.lang = voice?.lang ?? 'en-IN';
  utterance.pitch = clamp(character.voice.pitch * tone.pitch, 0, 2);
  utterance.rate = clamp(character.voice.rate * tone.rate, 0.5, 2);
  synth.speak(utterance);
}

export const stopSpeaking = () => canSpeak() && window.speechSynthesis.cancel();
