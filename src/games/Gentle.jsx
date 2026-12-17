// A soft nudge for a choice that does not fit yet. Never red, never "wrong".
export default function Gentle({ show, lang }) {
  if (!show) return null;
  return <p className="game-gentle" role="status">{lang === 'hi' ? 'हम्म, एक बार और देखिए।' : 'Hmm, have another look.'}</p>;
}
