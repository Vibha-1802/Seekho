import { useSyncExternalStore } from 'react';
import { getPlayback, subscribe } from './speak.js';

export const usePlayback = () => useSyncExternalStore(subscribe, getPlayback);

/** Expression to show while a feedback message is read aloud. */
export const speakingExpression = (progress) =>
  progress < 0.3 ? 'cheering' : progress < 0.8 ? 'encouraging' : 'happy';
