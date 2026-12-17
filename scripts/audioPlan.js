// Every clip the app can play, built from the same data the screens use.
import data from '../src/data/characters.json' with { type: 'json' };
import voices from '../src/data/voices.json' with { type: 'json' };
import { getFeedback } from '../src/utils/getFeedback.js';
import { toSpeechText } from '../src/utils/speechText.js';

const clamp = (n, min, max) => Math.round(Math.min(max, Math.max(min, n)) * 100) / 100;
const hasDevanagari = (text) => /[\u0900-\u097F]/.test(text);

function request(character, toneId, speechText, model) {
  const voice = voices.characters[character.id];
  const tone = voices.tones[toneId];
  return {
    text: speechText,
    language_code: hasDevanagari(speechText) ? 'hi-IN' : 'en-IN',
    model,
    speaker: model === 'bulbul:v3' ? voice.speaker : voice.v4Speaker,
    pace: clamp(tone.pace * voice.paceScale, 0.5, 2),
    temperature: clamp(tone.temperature, 0.01, 1),
    speech_sample_rate: voices.sampleRate,
    output_audio_codec: voices.codec,
  };
}

/** The library: the tones and messages listed under "library" in voices.json. */
export function libraryPlan() {
  return data.characters.flatMap((character) =>
    data.tones.filter((t) => voices.library.tones.includes(t.id)).flatMap(({ id: tone }) => {
      const messages = [
        ...data.expressions.map((e) => [
          e.sample === 'greeting' ? 'introduction' : e.sample,
          character.samples[e.sample],
        ]),
        ['feedback', getFeedback(character.id, tone, data.demo.baseMessage).text],
        ['prompt', character.promptIntro],
      ];
      return messages.filter(([id]) => voices.library.messages.includes(id)).map(([messageId, displayText]) => {
        const speechText = toSpeechText(displayText);
        const file = `${voices.audioRoot}/${voices.characters[character.id].audioDir}/${tone}/${messageId}.${voices.codec}`;
        return {
          key: `${character.id}/${tone}/${messageId}`,
          character: character.id,
          path: `public/${file}`,
          file,
          displayText,
          speechText,
          body: request(character, tone, speechText, voices.model),
        };
      });
    }),
  );
}

/** One short Hindi and English clip per character, kept outside public/. */
export function auditionPlan(model = voices.model) {
  return data.characters.map((character) => {
    const voice = voices.characters[character.id];
    const body = request(character, 'playful', voice.audition.speechText, model);
    return {
      key: `audition/${character.id}`,
      character: character.id,
      path: `auditions/${voice.audioDir}-${body.speaker}.${voices.codec}`,
      displayText: voice.audition.displayText,
      speechText: voice.audition.speechText,
      body,
    };
  });
}
