import { useCoach } from '../context/CoachContext.jsx';

export default function TooHardButton() {
  const { selectedTone, setSelectedTone } = useCoach();
  const gentle = selectedTone === 'gentle';
  return (
    <button type="button" className="secondary" disabled={gentle} onClick={() => setSelectedTone('gentle')}>
      {gentle ? 'Gentle tone is on' : 'Too hard?'}
    </button>
  );
}
