import { useCoach } from '../context/CoachContext.jsx';
import Avatar from './Avatar.jsx';
import ToneSelector from './ToneSelector.jsx';

export default function MeetCoach({ onStart, onBack }) {
  const { character } = useCoach();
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
      <button type="button" className="secondary" onClick={onBack}>Choose another coach</button>
    </section>
  );
}
