// Which provider to use. Order: ?provider=, then the dev panel's saved choice,
// then VITE_TRANSCRIPTION_PROVIDER, then Sarvam.
export const MODES = ['sarvam', 'whisper', 'compare'];
const KEY = 'didi.provider';

const read = () => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
};

export function getMode() {
  const fromUrl = new URLSearchParams(window.location.search).get('provider');
  return [fromUrl, read(), import.meta.env.VITE_TRANSCRIPTION_PROVIDER].find((m) => MODES.includes(m)) ?? 'sarvam';
}

export function saveMode(mode) {
  try {
    localStorage.setItem(KEY, mode);
  } catch {
    // The choice then lasts only until the page closes.
  }
}

export const debugEnabled = () => new URLSearchParams(window.location.search).get('debug') === '1';
