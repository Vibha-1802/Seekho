// Post the letter to Past, Present or Future, then choose the verb that matches its time.
import { useState } from 'react';
import Gentle from './Gentle.jsx';

const BOXES = [['past', 'Past', 'बीता', '📅'], ['present', 'Present', 'अभी', '🕒'], ['future', 'Future', 'आगे', '🚀']];

export default function TimePostOffice({ content, round, follow, step, lang, success, onDiscover }) {
  const [box, setBox] = useState(null);
  const [nudge, setNudge] = useState(false);
  const [verbs] = useState(() => [...round.options].sort(() => Math.random() - 0.5));
  return (
    <div className="post-scene">
      <div className={`post-letter${box ? ` in-${box}` : ''}${success ? ' stamped' : ''}`}>
        {/* A follow-up is a new letter to another mailbox; the instruction is shown once, below. */}
        <span aria-hidden="true">✉️</span> {follow
          ? `${lang === 'hi' ? 'नई चिट्ठी →' : 'New letter →'} ${BOXES.find(([id]) => id === follow.time)?.[lang === 'hi' ? 2 : 1] ?? ''} ${BOXES.find(([id]) => id === follow.time)?.[3] ?? ''}`
          : content.notice.letter}
        {success && <span className="post-stamp" aria-hidden="true">DELIVERED</span>}
      </div>
      {step === 'discover' && !follow && (
        <>
          <div className="post-boxes" role="group" aria-label={lang === 'hi' ? 'डाकबॉक्स' : 'Mailboxes'}>
            {BOXES.map(([id, en, hi, icon]) => (
              <button key={id} type="button" className={`post-box post-${id}`} aria-pressed={box === id}
                onClick={() => { if (id === round.time) { setBox(id); setNudge(false); } else setNudge(true); }}>
                <span aria-hidden="true">{icon}</span>{lang === 'hi' ? hi : en}
              </button>
            ))}
          </div>
          {box && (
            <div className="post-verbs" role="group" aria-label={lang === 'hi' ? 'क्रिया चुनें' : 'Choose the verb'}>
              <p>{lang === 'hi' ? 'कौन-सी क्रिया इस समय से मिलती है?' : 'Which verb matches this time?'}</p>
              {verbs.map((v) => (
                <button key={v} type="button" className="post-verb" onClick={() => (round.answer.includes(v) ? onDiscover() : setNudge(true))}>{v}</button>
              ))}
            </div>
          )}
          <Gentle show={nudge} lang={lang} />
        </>
      )}
      {step === 'discover' && follow && <button type="button" className="game-main" onClick={onDiscover}>{lang === 'hi' ? 'चिट्ठी लिखें' : 'Write the letter'}</button>}
    </div>
  );
}
