// A film set. She directs the scene by placing role cards: Who, Doing what, What. Or finishes a scene.
import { useState } from 'react';
import Gentle from './Gentle.jsx';

const SLOTS = [['who', 'Who?', 'कौन?'], ['doing', 'Doing what?', 'क्या कर रहा है?'], ['what', 'What?', 'क्या?']];

export default function MovieDirector({ content, round, step, lang, success, onDiscover }) {
  const roles = round.roles;
  const [filled, setFilled] = useState({});
  const [nudge, setNudge] = useState(false);
  const [cards] = useState(() => (roles ? Object.values(roles).sort(() => Math.random() - 0.5) : []));
  const slot = SLOTS.find(([id]) => !filled[id]);

  function pick(card) {
    if (!slot) return;
    if (roles[slot[0]] !== card) { setNudge(true); return; }
    setNudge(false);
    const next = { ...filled, [slot[0]]: card };
    setFilled(next);
    if (Object.keys(next).length === 3) setTimeout(onDiscover, 500);
  }

  return (
    <div className={`film-scene${success ? ' rolling' : ''}`}>
      <div className="film-curtain left" aria-hidden="true" />
      <div className="film-curtain right" aria-hidden="true" />
      <div className="film-stage">
        <p className="film-clap" aria-hidden="true">🎬</p>
        <p className="film-line">
          {step === 'notice' ? content.notice.scene
            : step === 'say' ? (round.kind === 'finish' ? (success ? '✓' : '🎥') : round.target)
              : roles ? SLOTS.map(([id]) => filled[id] ?? '___').join(' ') : content.notice.scene}
        </p>
      </div>
      {step === 'discover' && roles && (
        <>
          <div className="film-slots">
            {SLOTS.map(([id, en, hi]) => <div key={id} className={`film-slot${filled[id] ? ' done' : ''}${slot?.[0] === id ? ' now' : ''}`}><small>{lang === 'hi' ? hi : en}</small>{filled[id] ?? ''}</div>)}
          </div>
          <div className="film-cards" role="group" aria-label={lang === 'hi' ? 'रोल कार्ड' : 'Role cards'}>
            {cards.filter((c) => !Object.values(filled).includes(c)).map((c) => (
              <button key={c} type="button" className="film-card" onClick={() => pick(c)}>{c}</button>
            ))}
          </div>
          <Gentle show={nudge} lang={lang} />
        </>
      )}
      {step === 'discover' && !roles && round.kind === 'choose' && (
        <div className="film-cards">{round.options.map((o) => <button key={o} type="button" className="film-card" onClick={() => (round.answer.includes(o) ? onDiscover() : setNudge(true))}>{o}</button>)}<Gentle show={nudge} lang={lang} /></div>
      )}
      {step === 'discover' && round.kind === 'finish' && (
        <>
          <p>{lang === 'hi' ? round.prompt_hi : round.prompt_en}</p>
          <button type="button" className="game-main" onClick={onDiscover}>{lang === 'hi' ? 'एक्शन!' : 'Action!'}</button>
        </>
      )}
    </div>
  );
}
