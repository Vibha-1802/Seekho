// Plays the pre-generated Sarvam clips. There is no browser-voice fallback:
// a line without an up-to-date clip has no audio.
import manifest from '../data/audioManifest.json';

const clipFor = (key, text) => {
  const entry = manifest[key];
  return entry && entry.displayText === text ? entry : null;
};

export const canPlay = (key, text) => Boolean(clipFor(key, text));

// What is playing now: { key, progress } or null. Components subscribe to it.
let current = null;
let audio = null;
const listeners = new Set();
const publish = (next) => {
  current = next;
  listeners.forEach((notify) => notify());
};

export const subscribe = (notify) => {
  listeners.add(notify);
  return () => listeners.delete(notify);
};
export const getPlayback = () => current;

export function stopSpeaking() {
  if (audio) {
    audio.pause();
    audio = null;
  }
  if (current) publish(null);
}

export function speak({ key, text }) {
  stopSpeaking();
  const clip = clipFor(key, text);
  if (!clip) return;

  const player = new Audio(`${import.meta.env.BASE_URL}${clip.file}`);
  audio = player;
  // Events from a line that has since been stopped or replaced are ignored.
  const end = () => audio === player && stopSpeaking();
  player.onerror = end;
  player.onended = end;
  player.ontimeupdate = () => {
    if (audio === player && player.duration) publish({ key, progress: player.currentTime / player.duration });
  };
  publish({ key, progress: 0 });
  player.play()?.catch(end);
}
