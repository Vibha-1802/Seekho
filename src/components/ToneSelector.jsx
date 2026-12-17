import data from '../data/characters.json';
import { useCoach } from '../context/CoachContext.jsx';

export default function ToneSelector() {
  const { selectedTone, setSelectedTone } = useCoach();
  return (
    <div className="segmented" role="group" aria-label="Tone">
      {data.tones.map((t) => (
        <button key={t.id} type="button" aria-pressed={t.id === selectedTone} onClick={() => setSelectedTone(t.id)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}
