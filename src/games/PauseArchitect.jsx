// Her words are a bridge. A gap shows where she paused inside an idea. A resting log belongs at the end
// of each sentence or idea: pausing there sounds natural, so she places logs there and closes the gaps.
import { useState } from 'react';

function Groups({ words, rest }) {
  // The finished bridge: one section per idea, a resting log between them.
  const groups = [];
  let start = 0;
  rest.forEach((end) => { groups.push(words.slice(start, end + 1)); start = end + 1; });
  return (
    <ol className="bridge bridge-done">
      {groups.map((g, n) => (
        <li key={n} className="bridge-plank-wrap">
          <span className="bridge-plank">{g.map((w) => w.text).join(' ')}</span>
          {n < groups.length - 1 && <span className="bridge-log" aria-label="a natural pause">🪵</span>}
        </li>
      ))}
    </ol>
  );
}

export default function PauseArchitect({ content, round, step, lang, beginner, hint, success, onDiscover }) {
  const words = content.notice.words;
  const rest = round.rest_after;
  const [placed, setPlaced] = useState([]);
  const [nudge, setNudge] = useState('');
  const show = beginner || hint;
  const hi = lang === 'hi';

  function place(i) {
    if (!rest.includes(i)) {
      setNudge(hi ? 'यहाँ विचार अभी चल रहा है। विचार या वाक्य के अंत में रखें।' : 'This idea is still going here. Try the end of a sentence or idea.');
      return;
    }
    setNudge('');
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

      {step === 'say' ? <Groups words={words} rest={rest} /> : (
        <ol className="bridge" aria-label={hi ? 'आपके शब्द, पुल की तरह' : 'Your words as a bridge'}>
          {words.map((w, i) => (
            <li key={w.i} className="bridge-plank-wrap">
              <span className="bridge-plank">{w.text}</span>
              {step === 'notice' && w.gap_after_s && <span className="bridge-gap">{hi ? 'रुकीं' : 'paused'} {w.gap_after_s} s</span>}
              {/* Only the places that matter: where she paused, and where an idea ends. */}
              {step === 'discover' && (rest.includes(i) || w.gap_after_s) && (
                <button type="button"
                  className={`bridge-spot${placed.includes(i) ? ' placed' : ''}${show && rest.includes(i) ? ' suggested' : ''}${w.gap_after_s ? ' was-gap' : ''}`}
                  aria-label={`${hi ? 'यहाँ आराम, इसके बाद:' : 'Rest after'} ${w.text}`} onClick={() => place(i)}>
                  {placed.includes(i) ? '🪵' : w.gap_after_s ? `${hi ? 'रुकीं' : 'paused'} ${w.gap_after_s}s` : '＋'}
                </button>
              )}
            </li>
          ))}
        </ol>
      )}

      {step === 'notice' && (
        <p>{hi ? 'जहाँ "रुकीं" लिखा है, वहाँ आप एक विचार के बीच में रुकीं। पुल वहाँ टूट जाता है।'
          : 'Where it says "paused", you stopped in the middle of an idea. The bridge breaks there.'}</p>
      )}
      {step === 'discover' && <p>{hi ? round.prompt_hi : round.prompt_en}</p>}
      {step === 'say' && (
        <p>{hi ? 'हर वाक्य के बाद थोड़ा रुकें, वाक्य के बीच में नहीं।' : 'Pause after each sentence, not in the middle of one.'}</p>
      )}
      {nudge && <p className="game-gentle" role="status">{nudge}</p>}
    </div>
  );
}
