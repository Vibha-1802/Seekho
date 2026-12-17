// Her sentence is a bridge. Gaps show where she paused. She places resting platforms at the ends of ideas.
import { useState } from 'react';

export default function PauseArchitect({ content, round, step, lang, beginner, hint, success, onDiscover }) {
  const words = content.notice.words;
  const [placed, setPlaced] = useState([]);
  const [nudge, setNudge] = useState(false);
  const rest = round.rest_after;
  const show = beginner || hint;

  function place(i) {
    if (!rest.includes(i)) { setNudge(true); return; }
    setNudge(false);
    const next = placed.includes(i) ? placed : [...placed, i];
    setPlaced(next);
    if (rest.every((r) => next.includes(r))) setTimeout(onDiscover, 600);
  }

  return (
    <div className="bridge-scene">
      <svg className="bridge-water" viewBox="0 0 320 60" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 30 Q40 20 80 30 T160 30 T240 30 T320 30 V60 H0Z" />
      </svg>
      <div className={`bridge-walker${success ? ' crossed' : ''}`} aria-hidden="true">🚶‍♀️</div>
      <ol className="bridge" aria-label={lang === 'hi' ? 'आपका वाक्य, पुल की तरह' : 'Your sentence as a bridge'}>
        {words.map((w, i) => (
          <li key={w.i} className="bridge-plank-wrap">
            <span className="bridge-plank">{w.text}</span>
            {step === 'notice' && w.gap_after_s && <span className="bridge-gap" title="pause">{w.gap_after_s} s</span>}
            {step === 'discover' && i < words.length && (
              <button type="button" className={`bridge-spot${placed.includes(i) ? ' placed' : ''}${show && rest.includes(i) ? ' suggested' : ''}`}
                aria-label={`${lang === 'hi' ? 'यहाँ आराम' : 'Rest here, after'} ${w.text}`} onClick={() => place(i)}>
                {placed.includes(i) ? '🪵' : '＋'}
              </button>
            )}
          </li>
        ))}
      </ol>
      {step === 'discover' && <p>{lang === 'hi' ? round.prompt_hi : round.prompt_en}</p>}
      {nudge && <p className="game-gentle">{lang === 'hi' ? 'यहाँ विचार अभी चल रहा है।' : 'This idea is still going here.'}</p>}
    </div>
  );
}
