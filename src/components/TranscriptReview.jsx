import { useCoach } from '../context/CoachContext.jsx';
import Avatar from './Avatar.jsx';

export default function TranscriptReview({ transcripts, audioUrl, compare, retrying, onRetry, onAgain, onDelete }) {
  const { character } = useCoach();
  const empty = transcripts.every((t) => !t.fullText);
  const incomplete = transcripts.some((t) => t.incomplete);

  return (
    <section className="speak" aria-labelledby="review-title">
      <Avatar character={character} expression="cheering" className="avatar-large centred" />
      <h1 id="review-title">You did it. Here are your words.</h1>
      {transcripts.map((t) => (
        <div className="bubble coach" key={t.provider}>
          {compare && <strong>{t.provider}</strong>}
          <p>{t.fullText || 'No words were written this time. Your recording is safe below.'}</p>
        </div>
      ))}
      {(empty || incomplete) && (
        <button type="button" className="secondary" onClick={onRetry} disabled={retrying}>
          {retrying ? 'Writing your words…' : 'Write my words again'}
        </button>
      )}
      <p>Listen to yourself:</p>
      <audio controls src={audioUrl} preload="metadata" />
      <button type="button" className="primary big" onClick={onAgain}>Record again</button>
      <button type="button" className="secondary" onClick={onDelete}>Delete my recording</button>
    </section>
  );
}
