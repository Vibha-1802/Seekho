import { useCoach } from '../context/CoachContext.jsx';
import { canSpeak, speak } from '../utils/speak.js';

export default function HearButton({ text }) {
  const { character, tone } = useCoach();
  if (!canSpeak()) return <p className="note">This browser cannot read aloud. You can still read along.</p>;
  return (
    <button type="button" className="primary" onClick={() => speak(text, character, tone)}>
      Hear me
    </button>
  );
}
