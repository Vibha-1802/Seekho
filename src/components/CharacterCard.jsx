import Avatar from './Avatar.jsx';

export default function CharacterCard({ character, selected, onSelect }) {
  return (
    <button
      type="button"
      className="card"
      style={{ '--tint': character.color }}
      aria-pressed={selected}
      onClick={() => onSelect(character.id)}
    >
      <Avatar character={character} expression={selected ? 'cheering' : 'happy'} />
      <span className="card-name">{character.name}</span>
      <span className="card-line">{character.oneLine}</span>
      <span className="card-state">{selected ? 'Your coach' : 'Choose'}</span>
    </button>
  );
}
