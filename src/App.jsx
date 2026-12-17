import { useEffect, useState, useSyncExternalStore } from 'react';
import { useCoach } from './context/CoachContext.jsx';
import { stopSpeaking } from './utils/speak.js';
import BottomNav from './components/BottomNav.jsx';
import CharacterDetail from './components/CharacterDetail.jsx';
import CharacterPicker from './components/CharacterPicker.jsx';
import ChatPreview from './components/ChatPreview.jsx';

const WIDE = '(min-width: 48rem)';
const subscribe = (notify) => {
  const query = window.matchMedia(WIDE);
  query.addEventListener('change', notify);
  return () => query.removeEventListener('change', notify);
};

export default function App() {
  const wide = useSyncExternalStore(subscribe, () => window.matchMedia(WIDE).matches);
  const [view, setView] = useState('pick');
  const { selectedCharacter, selectedTone, character } = useCoach();

  useEffect(() => stopSpeaking, [view, selectedCharacter, selectedTone]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view]);

  // On wide screens the picker is always visible, so the panel shows detail or chat.
  const panel = view === 'chat' ? 'chat' : 'detail';
  const content = panel === 'chat' ? <ChatPreview /> : <CharacterDetail key={selectedCharacter} />;

  if (wide) {
    return (
      <div className="layout">
        <main><CharacterPicker onChoose={() => {}} /></main>
        <aside className="panel">
          <div className="segmented" role="group" aria-label="Panel">
            <button type="button" aria-pressed={panel === 'detail'} onClick={() => setView('detail')}>About {character.name}</button>
            <button type="button" aria-pressed={panel === 'chat'} onClick={() => setView('chat')}>Chat preview</button>
          </div>
          {content}
        </aside>
      </div>
    );
  }

  return (
    <>
      <main className="single">
        {view === 'pick' ? <CharacterPicker onChoose={() => setView('detail')} /> : content}
      </main>
      <BottomNav view={view} onChange={setView} />
    </>
  );
}
