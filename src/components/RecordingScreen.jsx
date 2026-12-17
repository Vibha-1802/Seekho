import { useCoach } from '../context/CoachContext.jsx';
import { MAX_SECONDS } from '../services/audio/recorder.js';
import Avatar from './Avatar.jsx';
import LiveTranscript from './LiveTranscript.jsx';
import Waveform from './Waveform.jsx';

const RADIUS = 54;
const LENGTH = 2 * Math.PI * RADIUS;
const ENCOURAGE_AT = 22;

export default function RecordingScreen({ seconds, analyser, streams, compare, finishing, onDone }) {
  const { character } = useCoach();
  const whole = Math.min(MAX_SECONDS, Math.floor(seconds));
  const expression = finishing ? 'happy' : seconds >= ENCOURAGE_AT ? 'encouraging' : 'thinking';

  return (
    <section className="recording" aria-label="Recording">
      <div className="recorder">
        <div className="ring">
          <svg className="dial" viewBox="0 0 120 120" aria-hidden="true">
            <circle cx="60" cy="60" r={RADIUS} className="ring-track" />
            <circle
              cx="60" cy="60" r={RADIUS} className="ring-fill"
              strokeDasharray={LENGTH}
              strokeDashoffset={LENGTH * (1 - Math.min(1, seconds / MAX_SECONDS))}
            />
          </svg>
          <Avatar character={character} expression={expression} />
        </div>
        <p role="timer">{whole} of {MAX_SECONDS} seconds</p>
        <Waveform analyser={analyser} />
        <p>{finishing ? 'Just a moment, checking your words carefully…' : seconds >= ENCOURAGE_AT ? 'Lovely. Finish your thought.' : `${character.name} is listening.`}</p>
        <button type="button" className="primary big" onClick={onDone} disabled={finishing}>Done</button>
      </div>
      <LiveTranscript streams={streams} compare={compare} />
    </section>
  );
}
