// "Say it with me": she hears the English phrase, says it, and sees what was heard. No scores.
import { useRef, useState } from 'react';
import { createRecorder, microphoneSupported } from '../services/audio/recorder.js';
import { joinPcm, pcmToWav } from '../services/audio/wav.js';
import { postAudio } from '../services/transcription/api.js';
import { saidIt } from '../utils/voice.js';

export default function SayItWithMe({ target, hindi, onListen }) {
  const [state, setState] = useState('idle'); // idle | listening | recording | checking | done
  const [heard, setHeard] = useState('');
  const rec = useRef(null);

  async function stop() {
    const current = rec.current;
    if (!current) return;
    rec.current = null;
    setState('checking');
    await current.recorder.stop();
    try {
      const result = await postAudio('sarvam', pcmToWav(joinPcm(current.chunks)));
      setHeard(result.text ?? result.transcript ?? '');
    } catch {
      setHeard('');
    }
    setState('done');
  }

  async function start() {
    if (!microphoneSupported()) return;
    setHeard('');
    setState('listening');
    await onListen?.();
    const chunks = [];
    try {
      const recorder = await createRecorder({ onChunk: (c) => chunks.push(c), onLimit: () => stop() });
      // Listens until she presses Stop (the recorder's own 30-second limit is the only cut-off).
      rec.current = { recorder, chunks };
      setState('recording');
    } catch {
      setState('idle');
    }
  }

  const matched = state === 'done' && saidIt(heard, target);
  return (
    <div className="say-with-me">
      {state === 'recording'
        ? <button type="button" className="primary" onClick={stop}>{hindi ? 'रोकें' : 'Stop'}</button>
        : (
          <button type="button" className="secondary" onClick={start} disabled={state === 'listening' || state === 'checking'}>
            {state === 'listening' ? (hindi ? 'सुनिए…' : 'Listen…') : state === 'checking' ? (hindi ? 'सुन रही हूँ…' : 'Checking…')
              : (hindi ? 'मेरे साथ बोलिए' : 'Say it with me')}
          </button>
        )}
      {state === 'recording' && (
        <p role="status">{hindi ? 'अब आप बोलिए। पूरा होने पर "रोकें" दबाएँ।' : 'Your turn. Say it, then press Stop when you finish.'}</p>
      )}
      {state === 'done' && (
        <p role="status">
          {matched
            ? (hindi ? 'बहुत बढ़िया! आपने कहा: ' : 'Lovely, you said it! I heard: ')
            : (hindi ? 'अच्छी कोशिश! मैंने सुना: ' : 'Nice try! I heard: ')}
          <strong>{heard || '…'}</strong>
          {!matched && (hindi ? ' चाहें तो एक बार और।' : ' Want to say it once more?')}
        </p>
      )}
    </div>
  );
}
