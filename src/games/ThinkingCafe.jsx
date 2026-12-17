// A café counter. Her fillers rise as steam. "My thought is brewing" gives a quiet moment. No timer.
import { useState } from 'react';

export default function ThinkingCafe({ content, round, step, lang, success, said = [], onDiscover }) {
  const [brewing, setBrewing] = useState(false);
  return (
    <div className="cafe-scene">
      <div className="cafe-counter">
        <div className="cafe-cup" aria-hidden="true">
          <span className="cafe-steam">{(step === 'notice' ? content.notice.steam : []).map((f, i) => <span key={i}>{f}</span>)}</span>
          {brewing ? '🫖' : '☕'}
        </div>
        <div className="cafe-order">
          <small>{lang === 'hi' ? 'ऑर्डर' : 'Order'}</small>
          <p>{step === 'notice' ? content.notice.sentence : round.order}</p>
        </div>
      </div>
      {step === 'say' && <p className="cafe-cups" aria-label={lang === 'hi' ? 'तैयार कप' : 'Cups served'}>{'☕'.repeat(said.length) || (success ? '☕' : '…')}</p>}
      {step === 'discover' && (round.brew_button ? (
        brewing ? (
          <>
            <p role="status">{lang === 'hi' ? 'आराम से सोचिए। कोई जल्दी नहीं।' : 'Take your time. There is no rush.'}</p>
            <button type="button" className="game-main" onClick={onDiscover}>My thought is ready</button>
          </>
        ) : (
          <button type="button" className="game-main" onClick={() => setBrewing(true)}>My thought is brewing</button>
        )
      ) : (
        <>
          <p>{lang === 'hi' ? 'इस बार बटन नहीं है। बोलते समय ज़रूरत हो तो बस चुपचाप रुकिए।' : 'No button this time. If you need a moment while speaking, just pause quietly.'}</p>
          <button type="button" className="game-main" onClick={onDiscover}>{lang === 'hi' ? 'मैं तैयार हूँ' : "I'm ready"}</button>
        </>
      ))}
    </div>
  );
}
