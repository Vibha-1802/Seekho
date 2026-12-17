// A camera and a photo album. Each idea said comfortably becomes a photo.
export default function ListeningCamera({ content, round, step, lang, said = [], success, onDiscover }) {
  const ideas = content.notice.ideas;
  const captured = content.rounds.filter((r) => said.includes(r.target)).map((r) => r.topic);
  return (
    <div className="cam-scene">
      <div className={`cam-body${success ? ' flash' : ''}`} aria-hidden="true">
        <span className="cam-lens">{step === 'notice' ? '📷' : round.emoji}</span>
      </div>
      <ul className="cam-album" aria-label={lang === 'hi' ? 'फ़ोटो एल्बम' : 'Photo album'}>
        {ideas.map((i) => (
          <li key={i.topic} className={`cam-photo${captured.includes(i.topic) ? ' taken' : ''}`}>
            <span aria-hidden="true">{captured.includes(i.topic) ? i.emoji : '？'}</span>
            <small>{i.topic}</small>
          </li>
        ))}
      </ul>
      {step === 'discover' && (
        <>
          <p>{round.prompt_en}</p>
          <button type="button" className="game-main" onClick={onDiscover}>{lang === 'hi' ? 'फ़ोकस करें' : 'Focus the camera'}</button>
        </>
      )}
    </div>
  );
}
