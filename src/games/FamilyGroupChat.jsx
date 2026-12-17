// A made-up family chat passes her information between people. She picks the reply that fits.
import { useState } from 'react';
import Gentle from './Gentle.jsx';

export default function FamilyGroupChat({ content, round, follow, step, lang, success, onDiscover }) {
  const [nudge, setNudge] = useState(false);
  const turn = follow ?? { speaker: round.speaker, prompt: round.question, options: round.options, answer: round.answer };
  const [options] = useState(() => [...(turn.options ?? [])].sort(() => Math.random() - 0.5));
  return (
    <div className="chat-scene">
      <div className="chat-head"><span aria-hidden="true">👪</span> {lang === 'hi' ? 'परिवार (बनावटी चैट)' : 'Family (a made-up chat)'}</div>
      <div className="chat-log">
        {content.notice.messages.map((m) => <p key={m.text} className="chat-bubble me">{m.text}</p>)}
        {step !== 'notice' && (
          <>
            <p className="chat-bubble them"><span className="chat-name">{turn.speaker ?? 'Cousin (made-up)'}</span>{turn.prompt ?? turn.question}</p>
            {step === 'say' && <p className={`chat-bubble me typing${success ? ' sent' : ''}`}>{success ? '🎤 ✓' : '🎤 …'}</p>}
          </>
        )}
      </div>
      {step === 'discover' && (
        <div className="chat-replies" role="group" aria-label={lang === 'hi' ? 'जवाब चुनें' : 'Choose a reply'}>
          {options.map((o) => (
            <button key={o} type="button" className="chat-reply"
              onClick={() => ((turn.answer ?? []).includes(o) ? onDiscover() : setNudge(true))}>{o}</button>
          ))}
          <Gentle show={nudge} lang={lang} />
        </div>
      )}
    </div>
  );
}
