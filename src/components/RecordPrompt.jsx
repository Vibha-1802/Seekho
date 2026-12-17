import { useEffect } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import { canPlay, speak } from '../utils/speak.js';
import Avatar from './Avatar.jsx';
import HearButton from './HearButton.jsx';

const PROBLEMS = {
  denied: "No problem. We can't hear you yet because the microphone is off. Allow it when your phone asks, or tap the lock icon near the web address, then try again.",
  nomic: 'We could not find a microphone. Please connect one, then try again.',
  unsupported: 'This browser cannot record. Please open the app in Chrome, using a secure (https) address or localhost.',
  other: 'The microphone did not start. Close other apps that may be using it, then try again.',
};

export default function RecordPrompt({ problem, notice, busy, onRecord, onBack }) {
  const { character, tone } = useCoach();
  const text = character.promptIntro;
  // Same words in every tone, so there is one clip.
  const key = `${character.id}/gentle/prompt`;
  const hasClip = canPlay(key, text);

  useEffect(() => {
    if (hasClip) speak({ key, text });
  }, [key, text, hasClip]);

  return (
    <section className="speak" aria-labelledby="prompt-title">
      <Avatar character={character} expression={problem ? 'encouraging' : 'happy'} className="avatar-large centred" />
      <div className="bubble coach"><p>{text}</p></div>
      {hasClip && <HearButton text={text} messageId="prompt" clipTone="gentle" />}
      <h1 id="prompt-title" className="question">Tell me about yourself.</h1>
      <p>You have 30 seconds. Hindi is welcome, English is welcome, mixing is welcome.</p>
      {notice && <p className="kind" role="status">{notice}</p>}
      {problem && <p className="kind" role="alert">{PROBLEMS[problem]}</p>}
      <button type="button" className="primary big" onClick={onRecord} disabled={busy}>
        {busy ? 'Starting the microphone…' : problem ? 'Try again' : 'Record'}
      </button>
      <p className="note">
        We will ask to use your microphone. Your voice is sent to be written as text, and we don't keep it on our server.
        <br />
        <span lang="hi-Latn">Mic on karne ke liye “Allow” dabaiye. Aap kabhi bhi ruk sakti hain.</span>
      </p>
      <button type="button" className="secondary" onClick={onBack}>Back to {character.name}</button>
    </section>
  );
}
