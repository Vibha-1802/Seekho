import { createContext, useContext, useMemo, useState } from 'react';
import data from '../data/characters.json';

const CoachContext = createContext(null);

export function CoachProvider({ children }) {
  const [selectedCharacter, setSelectedCharacter] = useState(data.characters[0].id);
  const [selectedTone, setSelectedTone] = useState('gentle');

  const value = useMemo(() => ({
    selectedCharacter,
    setSelectedCharacter,
    selectedTone,
    setSelectedTone,
    character: data.characters.find((c) => c.id === selectedCharacter),
    tone: data.tones.find((t) => t.id === selectedTone),
  }), [selectedCharacter, selectedTone]);

  return <CoachContext.Provider value={value}>{children}</CoachContext.Provider>;
}

export const useCoach = () => useContext(CoachContext);
