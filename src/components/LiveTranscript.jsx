import { useEffect, useRef } from 'react';

// Lighter words may still change. Text is shown exactly as it was returned.
function Words({ segments }) {
  if (!segments.length) return <p className="note">Your words will appear here as you speak.</p>;
  return (
    <p>
      {segments.map((s, i) => (
        <span key={i} className={s.final ? 'firm' : 'soft'}>{s.text} </span>
      ))}
    </p>
  );
}

/** streams: [{ provider, segments }]. Two streams appear only in compare mode. */
export default function LiveTranscript({ streams, compare }) {
  const box = useRef(null);
  useEffect(() => {
    box.current.querySelectorAll('.words').forEach((el) => { el.scrollTop = el.scrollHeight; });
  }, [streams]);

  // Outside compare mode show the newest stream that has words.
  const shown = compare ? streams : [streams.filter((s) => s.segments.length).at(-1) ?? { segments: [] }];

  return (
    <div className={`transcripts ${compare ? 'compare' : ''}`} ref={box}>
      {(shown.length ? shown : [{ segments: [] }]).map((stream) => (
        <div className="bubble coach words" key={stream.provider ?? 'none'} aria-live="polite">
          {compare && <strong>{stream.provider}</strong>}
          <Words segments={stream.segments} />
        </div>
      ))}
    </div>
  );
}
