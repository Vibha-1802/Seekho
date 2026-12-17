import { useState } from 'react';
import data from '../data/characters.json';
import { useCoach } from '../context/CoachContext.jsx';
import { getFeedback } from '../utils/getFeedback.js';
import Avatar from './Avatar.jsx';
import FeedbackText from './FeedbackText.jsx';
import HearButton from './HearButton.jsx';
import ToneSelector from './ToneSelector.jsx';
import TooHardButton from './TooHardButton.jsx';

export default function CharacterDetail() {
  const { character, selectedTone } = useCoach();
  const [expression, setExpression] = useState('happy');
  const sampleKey = data.expressions.find((e) => e.id === expression).sample;
  const sample = character.samples[sampleKey];
  const feedback = getFeedback(character.id, selectedTone, data.demo.baseMessage);

  return (
    <section className="detail" aria-label={`About ${character.name}`}>
      <div className="stage" style={{ '--tint': character.color }}>
        <Avatar character={character} expression={expression} className="avatar-large" />
        <h2>{character.name}</h2>
        <p className="role">{character.role}</p>
        <p className="catchphrase">“{character.catchphrase}”</p>
      </div>
      <p>{character.personality}</p>

      <div className="expressions" role="group" aria-label="Expression">
        {data.expressions.map((e) => (
          <button key={e.id} type="button" aria-pressed={e.id === expression} onClick={() => setExpression(e.id)}>
            <Avatar character={character} expression={e.id} />
            {e.label}
          </button>
        ))}
      </div>
      <div className="bubble coach" aria-live="polite"><p>{sample}</p></div>
      <HearButton text={sample} />

      <h3>How {character.name} gives a tip</h3>
      <ToneSelector />
      <div className="bubble coach" aria-live="polite"><FeedbackText feedback={feedback} /></div>
      <div className="actions">
        <HearButton text={feedback.text} />
        <TooHardButton />
      </div>
    </section>
  );
}
