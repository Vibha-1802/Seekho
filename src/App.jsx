import { useEffect, useState, useSyncExternalStore } from 'react';
import { useCoach } from './context/CoachContext.jsx';
import { stopSpeaking } from './utils/speak.js';
import BottomNav from './components/BottomNav.jsx';
import CharacterDetail from './components/CharacterDetail.jsx';
import CharacterPicker from './components/CharacterPicker.jsx';
import ChatPreview from './components/ChatPreview.jsx';
import MeetCoach from './components/MeetCoach.jsx';
import SpeakFlow from './components/SpeakFlow.jsx';
import GameShell from './games/GameShell.jsx';

const WIDE = '(min-width: 48rem)';
const subscribe = (notify) => {
  const query = window.matchMedia(WIDE);
  query.addEventListener('change', notify);
  return () => query.removeEventListener('change', notify);
};

export default function App() {
  const wide = useSyncExternalStore(subscribe, () => window.matchMedia(WIDE).matches);
  const [view, setView] = useState('pick');
  const [busy, setBusy] = useState(false); // recording or playing: hide the navigation
  const [gameId, setGameId] = useState(null); // a game opened from "A game for you" on Meet your coach
  const { selectedCharacter, selectedTone, character } = useCoach();

  useEffect(() => stopSpeaking, [view, selectedCharacter, selectedTone]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view]);

  // Phase 2: picking a coach leads to "Meet your coach", then the speaking flow.
  if (view === 'game') {
    return (
      <main className="focus">
        <GameShell key={gameId} gameId={gameId} onNext={setGameId} onClose={() => setView('meet')} onRecordAgain={() => setView('speak')} />
      </main>
    );
  }

  if (view === 'meet' || view === 'speak') {
    return (
      <>
        <main className="focus">
          {view === 'meet'
            ? <MeetCoach onStart={() => setView('speak')} onBack={() => setView('pick')} onPlayGame={(id) => { setGameId(id); setView('game'); }} />
            : <SpeakFlow key={selectedCharacter} onBack={() => setView('meet')} onBusy={setBusy} />}
        </main>
        {!wide && !busy && <BottomNav view={view === 'meet' ? 'pick' : view} onChange={setView} />}
        {wide && !busy && view === 'speak' && (
          <button type="button" className="secondary home" onClick={() => setView('pick')}>All coaches</button>
        )}
      </>
    );
  }

  // On wide screens the picker is always visible, so the panel shows detail or chat.
  const panel = view === 'chat' ? 'chat' : 'detail';
  const content = panel === 'chat' ? <ChatPreview /> : <CharacterDetail key={selectedCharacter} />;

  if (wide) {
    return (
      <div className="layout">
        <main><CharacterPicker onChoose={() => setView('meet')} /></main>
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
        {view === 'pick' ? <CharacterPicker onChoose={() => setView('meet')} /> : content}
      </main>
      <BottomNav view={view} onChange={setView} />
    </>
  );
}
