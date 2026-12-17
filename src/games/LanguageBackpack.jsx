// Her Hindi phrases become English expressions to keep. Tap a card to flip it, then pack it.
import { useState } from 'react';

export default function LanguageBackpack({ content, round, follow, step, lang, success, said = [], onDiscover }) {
  const [flipped, setFlipped] = useState(false);
  if (step === 'notice') {
    return (
      <div className="bp-scene">
        <div className="bp-bag" aria-hidden="true">🎒</div>
        <p>{lang === 'hi' ? 'आपने ये बातें हिंदी में कहीं:' : 'You said these in Hindi:'}</p>
        <ul className="bp-list">{content.notice.items.map((i) => <li key={i.hindi} lang="hi">{i.hindi}</li>)}</ul>
      </div>
    );
  }
  if (step === 'say') {
    return (
      <div className="bp-scene compact">
        <div className={`bp-bag${success ? ' bp-packed' : ''}`} aria-hidden="true">🎒</div>
        <p className="bp-count">{lang === 'hi' ? `बैग में: ${said.length}` : `In your backpack: ${said.length}`}</p>
        {follow && <p className="bp-made-up">{lang === 'hi' ? 'एक बनावटी स्थिति:' : 'A made-up situation:'}</p>}
      </div>
    );
  }
  return (
    <div className="bp-scene">
      <button type="button" className={`bp-card${flipped ? ' flipped' : ''}`} aria-pressed={flipped} onClick={() => setFlipped(true)}
        aria-label={flipped ? round.expression : `${round.card_hindi}. Tap to see the English`}>
        <span className="bp-front" lang="hi">{round.card_hindi}</span>
        <span className="bp-back">{round.expression}</span>
      </button>
      <p className="bp-tip">{lang === 'hi' ? round.prompt_hi : round.prompt_en}</p>
      {flipped && <button type="button" className="game-main" onClick={onDiscover}>{lang === 'hi' ? 'बैग में रखें' : 'Pack it'}</button>}
    </div>
  );
}
