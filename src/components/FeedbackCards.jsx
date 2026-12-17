import { useEffect, useRef, useState } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import data from '../data/characters.json';
import { fetchSpeech, logEvent } from '../services/analysis.js';
import { getFeedback } from '../utils/getFeedback.js';
import { stopSpeaking } from '../utils/speak.js';
import Avatar from './Avatar.jsx';

export default function FeedbackCards({ result, demo, onAgain, onDelete, onDone }) {
  const { character, selectedTone, setSelectedTone } = useCoach();
  const [simple, setSimple] = useState(false);
  const [voiceNote, setVoiceNote] = useState('');
  const audio = useRef(null);
  const cards = result.feedback;
  const fix = cards.try_this;
  const base = fix ? `${cards.strength} Try '${fix.suggested}' instead of '${fix.original}'.` : cards.strength;
  const voiced = getFeedback(character.id, selectedTone, base);
  const why = fix && (simple ? fix.why_simple || '' : fix.why);

  useEffect(() => {
    logEvent('exercise_completed', result.attempt_id);
    logEvent('retry_offered', result.attempt_id);
    const concept = result.english_grammar_analysis.patterns?.find((p) => p.occurrences.some((o) => o.original === fix?.original));
    if (fix) logEvent('strategy_delivered', result.attempt_id, { strategy: 'direct_explanation', concept_id: concept?.id });
    if (cards.bridge) logEvent('strategy_delivered', result.attempt_id, { strategy: 'hindi_to_english_scaffolding' });
  }, [result.attempt_id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { audio.current?.pause(); globalThis.speechSynthesis?.cancel(); }, []);

  async function hear(speed) {
    stopSpeaking();
    audio.current?.pause();
    globalThis.speechSynthesis?.cancel();
    setVoiceNote('');
    try {
      const blob = await fetchSpeech({ attempt_id: result.attempt_id, character_id: character.id, tone: selectedTone, speed });
      audio.current = new Audio(URL.createObjectURL(blob));
      await audio.current.play();
    } catch {
      // The coach's voice could not be made, so use the phone's own.
      if (!globalThis.speechSynthesis) return setVoiceNote('Voice is not available just now.');
      const tone = data.tones.find((t) => t.id === selectedTone);
      const line = new SpeechSynthesisUtterance(cards.upgraded);
      line.lang = 'en-IN';
      line.rate = tone.rate * (speed === 'slow' ? 0.75 : 1);
      line.pitch = tone.pitch;
      globalThis.speechSynthesis.speak(line);
      setVoiceNote('Using your phone’s voice this time.');
    }
    return undefined;
  }

  return (
    <section className="speak" aria-labelledby="feedback-title">
      <Avatar character={character} expression="encouraging" className="avatar-large centred" />
      <h1 id="feedback-title">Nicely done.</h1>
      {demo === true && <p>This is a typed demo. There is no recording behind it.</p>}
      {demo === 'words' && <p>Your coach read your words this time, so pauses and speed are not included.</p>}
      {result.llm.provider === null && <p>Your coach can only give short feedback right now.</p>}

      <div className="bubble coach"><p>{voiced.praise}</p></div>

      {cards.bridge && (
        <div className="fb-card">
          <h2>You knew what to say</h2>
          <p lang="hi">{cards.bridge.hindi}</p>
          <p><strong>{cards.bridge.english}</strong></p>
        </div>
      )}

      {voiced.tryText && (
        <div className="fb-card fb-try">
          <h2>Try this</h2>
          <p>{voiced.tryText}</p>
          {why && <p>{why}</p>}
        </div>
      )}

      {cards.upgraded && (
        <div className="fb-card">
          <h2>Your answer, upgraded</h2>
          <p>{cards.upgraded}</p>
          {demo !== true && (
            <div className="actions">
              <button type="button" className="secondary" onClick={() => hear('normal')}>Hear it</button>
              <button type="button" className="secondary" onClick={() => hear('slow')}>Hear it slowly</button>
            </div>
          )}
          {voiceNote && <p role="status">{voiceNote}</p>}
        </div>
      )}

      <div className="fb-card">
        <h2>One small next step</h2>
        <p>{simple ? cards.next_step_simple : cards.next_step}</p>
      </div>
      <p>{voiced.closer}</p>

      <button type="button" className="secondary" disabled={simple} onClick={() => { setSimple(true); setSelectedTone('gentle'); }}>
        {simple ? 'Gentle tone is on' : 'Too hard?'}
      </button>
      {demo !== true && (
        <button type="button" className="primary big" onClick={() => { logEvent('retry_accepted', result.attempt_id); onAgain(); }}>
          Try it again
        </button>
      )}
      <button type="button" className="secondary" onClick={() => { if (demo !== true) logEvent('retry_declined', result.attempt_id); onDone(); }}>
        Not now
      </button>
      <button type="button" className="secondary" onClick={onDelete}>Delete my attempt</button>
    </section>
  );
}
