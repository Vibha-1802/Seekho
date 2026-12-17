// Plays a card as ordered segments: Hindi explanations in a Hindi voice, English targets
// always in an English voice, so she hears English pronunciation she can copy.

export const browserLang = (segment) => (segment.lang === 'hi' ? 'hi-IN' : 'en-IN');

const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

function browserSay(segment, { rate = 1, pitch = 1, slow = false }) {
  const synth = globalThis.speechSynthesis;
  if (!synth) return Promise.reject(new Error('no browser voice'));
  return new Promise((resolve) => {
    const line = new SpeechSynthesisUtterance(segment.text);
    line.lang = browserLang(segment);
    const voice = synth.getVoices().find((v) => v.lang === line.lang)
      ?? synth.getVoices().find((v) => v.lang.startsWith(line.lang.slice(0, 2)));
    if (voice) line.voice = voice;
    line.rate = rate * (slow && segment.role === 'target' ? 0.75 : 1);
    line.pitch = pitch;
    line.onend = resolve;
    line.onerror = resolve;
    synth.speak(line);
  });
}

/**
 * fetchAudio(index) -> Promise<Blob> from the server (Sarvam Bulbul in the right language).
 * On failure that segment uses the browser voice with the segment's own language, and log() says so.
 */
export function playSegments(segments, { fetchAudio, speed = 'normal', rate, pitch, log = () => {}, onFallback = () => {} }) {
  let stopped = false;
  let player = null;
  const done = (async () => {
    for (let i = 0; i < segments.length && !stopped; i += 1) {
      const segment = segments[i];
      if (segment.role === 'pause') {
        await wait(1200);
        continue;
      }
      try {
        const blob = await fetchAudio(i);
        if (stopped) break;
        player = new Audio(URL.createObjectURL(blob));
        await new Promise((resolve, reject) => {
          player.onended = resolve;
          player.onerror = reject;
          player.play().catch(reject);
        });
      } catch {
        if (stopped) break;
        log(`voice fallback: browser ${browserLang(segment)} for segment ${i}`);
        onFallback();
        await browserSay(segment, { rate, pitch, slow: speed === 'slow' }).catch(() => {});
      }
      await wait(250);
    }
  })();
  return {
    done,
    stop() {
      stopped = true;
      player?.pause();
      globalThis.speechSynthesis?.cancel();
    },
  };
}

/** True when what she said contains most of the target's words. Used for a gentle message only. */
export function saidIt(heard, target) {
  const words = (s) => (s || '').toLowerCase().replace(/[^\p{L}\p{N}' ]+/gu, ' ').split(/\s+/).filter(Boolean);
  const want = words(target);
  const got = new Set(words(heard));
  if (!want.length) return false;
  return want.filter((w) => got.has(w)).length / want.length >= 0.8;
}
