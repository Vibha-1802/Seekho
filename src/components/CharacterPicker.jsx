import { useEffect, useRef, useState } from 'react';
import data from '../data/characters.json';
import { useCoach } from '../context/CoachContext.jsx';
import CharacterCard from './CharacterCard.jsx';

const { characters } = data;

export default function CharacterPicker({ onChoose }) {
  const { selectedCharacter, setSelectedCharacter } = useCoach();
  const track = useRef(null);
  const [index, setIndex] = useState(() => characters.findIndex((c) => c.id === selectedCharacter));

  const offsetOf = (i) => {
    const el = track.current;
    return el.children[i].offsetLeft - (el.clientWidth - el.children[i].clientWidth) / 2;
  };

  // Open the carousel on the current coach.
  useEffect(() => {
    track.current.scrollLeft = offsetOf(index);
  }, []);

  const onScroll = () => {
    const el = track.current;
    const distances = [...el.children].map((_, i) => Math.abs(offsetOf(i) - el.scrollLeft));
    setIndex(distances.indexOf(Math.min(...distances)));
  };

  const go = (step) =>
    track.current.scrollTo({ left: offsetOf(index + step), behavior: 'smooth' });

  return (
    <section className="picker" aria-labelledby="picker-title">
      <h1 id="picker-title">Who would you like to practise with?</h1>
      <div className="track" ref={track} onScroll={onScroll}>
        {characters.map((c) => (
          <CharacterCard
            key={c.id}
            character={c}
            selected={c.id === selectedCharacter}
            onSelect={(id) => { setSelectedCharacter(id); onChoose(); }}
          />
        ))}
      </div>
      <div className="pager">
        <button type="button" onClick={() => go(-1)} disabled={index <= 0}>Previous</button>
        <span aria-live="polite">{index + 1} of {characters.length}</span>
        <button type="button" onClick={() => go(1)} disabled={index >= characters.length - 1}>Next</button>
      </div>
    </section>
  );
}
