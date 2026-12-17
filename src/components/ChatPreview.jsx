import { useEffect, useState } from 'react';
import data from '../data/characters.json';
import { useCoach } from '../context/CoachContext.jsx';
import { getFeedback } from '../utils/getFeedback.js';
import { speakingExpression, usePlayback } from '../utils/usePlayback.js';
import Avatar from './Avatar.jsx';
import FeedbackText from './FeedbackText.jsx';
import HearButton from './HearButton.jsx';
import ToneSelector from './ToneSelector.jsx';
import TooHardButton from './TooHardButton.jsx';

const STEPS = ['thinking', 'cheering', 'encouraging', 'happy'];
const DELAY = 1400;

// Remounted (via key) whenever coach or tone changes, so the reply replays.
function Reply() {
  const { character, selectedTone } = useCoach();
  const [step, setStep] = useState(0);
  const feedback = getFeedback(character.id, selectedTone, data.demo.baseMessage);

  const playback = usePlayback();
  const reading = playback?.key === `${character.id}/${selectedTone}/feedback`;
  const expression = reading ? speakingExpression(playback.progress) : STEPS[step];

  useEffect(() => {
    if (step >= STEPS.length - 1) return undefined;
    const timer = setTimeout(() => setStep(step + 1), DELAY);
    return () => clearTimeout(timer);
  }, [step]);

  return (
    <>
      <div className="row">
        <Avatar key={expression} character={character} expression={expression} className="pop" />
        <div className="bubble coach" aria-live="polite">
          {step === 0 ? (
            <p className="note">{character.name} is thinking…</p>
          ) : (
            <FeedbackText
              feedback={{
                praise: feedback.praise,
                tryText: step >= 2 ? feedback.tryText : '',
                closer: step >= 3 ? feedback.closer : '',
              }}
            />
          )}
        </div>
      </div>
      <div className="actions">
        <HearButton text={feedback.text} messageId="feedback" />
        <button type="button" className="secondary" onClick={() => setStep(0)}>Play again</button>
        <TooHardButton />
      </div>
    </>
  );
}

export default function ChatPreview() {
  const { character, selectedTone } = useCoach();
  return (
    <section className="chat" aria-label={`Chat preview with ${character.name}`}>
      <h2>Chat with {character.name}</h2>
      <ToneSelector />
      <div className="bubble learner"><p>{data.demo.learner}</p></div>
      <Reply key={`${character.id}-${selectedTone}`} />
    </section>
  );
}
