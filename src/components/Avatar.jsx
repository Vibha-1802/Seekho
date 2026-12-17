import { useState } from 'react';
import PlaceholderAvatar from './PlaceholderAvatar.jsx';

// Final artwork is swapped in through characters.json: set avatar.type to
// "image" and give a path per expression under public/.
export default function Avatar({ character, expression = 'happy', className = '' }) {
  const [failed, setFailed] = useState(null);
  const { avatar, name } = character;
  const label = `${name}, ${expression}`;
  const path = avatar.type === 'image' ? avatar.src?.[expression] ?? avatar.src?.happy : null;

  if (path && failed !== path) {
    const url = `${import.meta.env.BASE_URL}${path.replace(/^\//, '')}`;
    return <img className={`avatar ${className}`} src={url} alt={label} onError={() => setFailed(path)} />;
  }
  return <PlaceholderAvatar character={character} expression={expression} label={label} className={className} />;
}
