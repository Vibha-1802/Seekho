// "See my full answer": the upgraded answer (and her Hindi with its English) on its own screen.
import { useState } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import data from '../data/characters.json';
import { fetchSpeech } from '../services/analysis.js';
import { playSegments } from '../utils/voice.js';
import Avatar from './Avatar.jsx';
import SayItWithMe from './SayItWithMe.jsx';

export default function FullAnswer({ result, demo, onBack }) {
  const { character, selectedTone } = useCoach();
  const [hindi] = useState(() => { try { return sessionStorage.getItem('didi-explain-lang') === 'hi'; } catch { return false; } });
  const cards = result.feedback;
  const segs = cards.segments?.[hindi ? 'hi' : 'en'] ?? {};
  const tone = data.tones.find((t) => t.id === selectedTone);

  function hear(card) {
    const items = (segs[card] ?? []).map((s, index) => ({ ...s, index }));
    return playSegments(items, {
      rate: tone?.rate, pitch: tone?.pitch,
      fetchAudio: (i) => fetchSpeech({ attempt_id: result.attempt_id, character_id: character.id, tone: selectedTone, card, lang: hindi ? 'hi' : 'en', index: items[i].index }),
    }).done;
  }

  return (
    <section className="speak" aria-labelledby="answer-title">
      <Avatar character={character} expression="happy" className="avatar-large centred" />
      <h1 id="answer-title">{hindi ? 'आपका पूरा जवाब' : 'Your full answer'}</h1>
      {cards.upgraded ? (
        <div className="fb-card">
          <h2>{hindi ? 'आपका जवाब, अंग्रेज़ी में' : 'Your answer, upgraded'}</h2>
          <p><strong>{cards.upgraded}</strong></p>
          <div className="actions"><button type="button" className="secondary" onClick={() => hear('upgraded')}>{hindi ? 'सुनिए' : 'Hear it'}</button></div>
          {demo !== true && <SayItWithMe target={cards.upgraded} hindi={hindi} />}
        </div>
      ) : <p>{hindi ? 'इस बार नया जवाब तैयार नहीं हो पाया।' : 'There is no upgraded answer this time.'}</p>}
      {cards.bridge && (
        <div className="fb-card">
          <h2>{hindi ? 'आपको पता था क्या कहना है' : 'You knew what to say'}</h2>
          <p lang="hi">{cards.bridge.hindi}</p>
          <p><strong>{cards.bridge.english}</strong></p>
          <div className="actions"><button type="button" className="secondary" onClick={() => hear('bridge')}>{hindi ? 'सुनिए' : 'Hear it'}</button></div>
        </div>
      )}
      <button type="button" className="primary big" onClick={onBack}>{hindi ? 'वापस' : 'Back to my feedback'}</button>
    </section>
  );
}
