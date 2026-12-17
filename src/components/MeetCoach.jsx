import { useEffect, useState } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import { loadGame, nextGame, setGameStatus } from '../services/analysis.js';
import Avatar from './Avatar.jsx';
import ToneSelector from './ToneSelector.jsx';

export default function MeetCoach({ onStart, onBack, onPlayGame }) {
  const { character } = useCoach();
  const [invite, setInvite] = useState(null); // at most one waiting game, chosen by the server
  useEffect(() => {
    let live = true;
    nextGame().then((r) => {
      if (!live) return;
      setInvite(r.invitation);
      if (r.invitation) loadGame(r.invitation.game_id).catch(() => {}); // prepared when its turn comes
    }).catch(() => {});
    return () => { live = false; };
  }, []);
  return (
    <section className="speak" aria-labelledby="meet-title">
      <div className="stage" style={{ '--tint': character.color }}>
        <Avatar character={character} expression="cheering" className="avatar-large" />
        <h1 id="meet-title">Meet your coach, {character.name}</h1>
        <p className="role">{character.oneLine}</p>
        <p className="catchphrase">“{character.catchphrase}”</p>
      </div>
      <p>How should {character.name} talk to you?</p>
      <ToneSelector />
      <button type="button" className="primary big" onClick={onStart}>Let's start</button>
      {invite && (
        <div className="fb-card fb-invite game-card-meet">
          <h2>A game for you: {invite.title}</h2>
          <p>{invite.why}</p>
          <div className="actions">
            <button type="button" className="primary" onClick={() => onPlayGame(invite.game_id)}>Play</button>
            <button type="button" className="secondary" onClick={() => { setGameStatus(invite.game_id, 'later'); setInvite(null); }}>Maybe later</button>
          </div>
        </div>
      )}
      <button type="button" className="secondary" onClick={onBack}>Choose another coach</button>
    </section>
  );
}
