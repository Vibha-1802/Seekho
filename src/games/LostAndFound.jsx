// A help desk. A visitor needs the small word that makes the meaning exact. Map scene for places.
import { useState } from 'react';
import Gentle from './Gentle.jsx';

const SPOTS = { on: '📦⬆', under: '📦⬇', beside: '📦➡', in: '📦⬛', at: '📍', near: '📍↔' };

export default function LostAndFound({ content, round, step, lang, success, onDiscover }) {
  const [nudge, setNudge] = useState(false);
  const [options] = useState(() => [...round.options].sort(() => Math.random() - 0.5));
  const map = round.scene === 'map';
  return (
    <div className={`desk-scene${map ? ' desk-map' : ''}`}>
      <div className="desk-shelf" aria-hidden="true">{map ? '🗺️ 🏠 📍' : '🎒 📱 🔑 📚 🧴'}</div>
      <p className="desk-visitor"><span aria-hidden="true">🧑‍💼</span> {lang === 'hi' ? 'आगंतुक का अनुरोध:' : "A visitor's note:"} “{content.notice.request}”</p>
      {step === 'discover' && (
        <>
          <p className="desk-gap">{round.gap}</p>
          <div className="desk-words" role="group" aria-label={lang === 'hi' ? 'छोटा शब्द चुनें' : 'Choose the small word'}>
            {options.map((o) => (
              <button key={o} type="button" className="desk-word" onClick={() => (round.answer.includes(o) ? onDiscover() : setNudge(true))}>
                <span aria-hidden="true">{SPOTS[o] ?? '🏷️'}</span> {o}
              </button>
            ))}
          </div>
          <Gentle show={nudge} lang={lang} />
        </>
      )}
      {step === 'say' && <p className={`desk-return${success ? ' returned' : ''}`} aria-hidden="true">{success ? '🤝 ✓' : '📦'}</p>}
    </div>
  );
}
