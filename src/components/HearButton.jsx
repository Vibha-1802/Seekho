import { useEffect } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import { canPlay, getPlayback, speak, stopSpeaking } from '../utils/speak.js';
import { usePlayback } from '../utils/usePlayback.js';

// clipTone pins a line whose words are the same in every tone to one clip.
export default function HearButton({ text, messageId, clipTone }) {
  const { character, tone } = useCoach();
  const playback = usePlayback();
  const key = `${character.id}/${clipTone ?? tone.id}/${messageId}`;
  const playing = playback?.key === key;

  // Stop this line if it leaves the screen or changes.
  useEffect(() => () => {
    if (getPlayback()?.key === key) stopSpeaking();
  }, [key]);

  if (!canPlay(key, text)) return <p className="note">Voice is available in the Gentle tone.</p>;
  return (
    <button
      type="button"
      className="primary"
      onClick={() => (playing ? stopSpeaking() : speak({ key, text }))}
    >
      {playing ? 'Stop' : 'Hear me'}
    </button>
  );
}
