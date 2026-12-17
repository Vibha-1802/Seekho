import data from '../data/characters.json';
import { useCoach } from '../context/CoachContext.jsx';
import { getFeedback } from '../utils/getFeedback.js';
import { speakingExpression, usePlayback } from '../utils/usePlayback.js';
import Avatar from './Avatar.jsx';
import FeedbackText from './FeedbackText.jsx';
import HearButton from './HearButton.jsx';
import ToneSelector from './ToneSelector.jsx';
import TooHardButton from './TooHardButton.jsx';

export default function CharacterDetail() {
  const { character, selectedTone } = useCoach();
  const introduction = character.samples.greeting;
  const feedback = getFeedback(character.id, selectedTone, data.demo.baseMessage);
  const playback = usePlayback();
  const readingTip = playback?.key === `${character.id}/${selectedTone}/feedback`;

  return (
    <section className="detail" aria-label={`About ${character.name}`}>
      <div className="stage" style={{ '--tint': character.color }}>
        <Avatar
          character={character}
          expression={readingTip ? speakingExpression(playback.progress) : 'happy'}
          className="avatar-large"
        />
        <h2>{character.name}</h2>
        <p className="role">{character.role}</p>
        <p className="catchphrase">“{character.catchphrase}”</p>
      </div>
      <p>{character.personality}</p>

      <div className="bubble coach"><p>{introduction}</p></div>
      <HearButton text={introduction} messageId="introduction" clipTone="gentle" />

      <h3>How {character.name} gives a tip</h3>
      <ToneSelector />
      <div className="bubble coach" aria-live="polite"><FeedbackText feedback={feedback} /></div>
      <div className="actions">
        <HearButton text={feedback.text} messageId="feedback" />
        <TooHardButton />
      </div>
    </section>
  );
}
