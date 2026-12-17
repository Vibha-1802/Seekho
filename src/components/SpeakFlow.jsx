// Prompt, recording and review. Leaving this flow discards the recording.
import { useCallback, useEffect, useRef, useState } from 'react';
import { createRecorder, microphoneSupported } from '../services/audio/recorder.js';
import { SAMPLE_RATE } from '../services/audio/wav.js';
import { getAvailability } from '../services/transcription/api.js';
import { createSession } from '../services/transcription/session.js';
import { debugEnabled, getMode, saveMode } from '../services/transcription/settings.js';
import { stopSpeaking } from '../utils/speak.js';
import DebugPanel from './DebugPanel.jsx';
import RecordPrompt from './RecordPrompt.jsx';
import RecordingScreen from './RecordingScreen.jsx';
import TranscriptReview from './TranscriptReview.jsx';

const problemFor = (error) => {
  if (error.name === 'NotAllowedError' || error.name === 'SecurityError') return 'denied';
  if (error.name === 'NotFoundError') return 'nomic';
  return 'other';
};

export default function SpeakFlow({ onBack, onBusy }) {
  const [stage, setStage] = useState('prompt'); // prompt | starting | recording | finishing | review
  const [mode, setMode] = useState(getMode);
  const [available, setAvailable] = useState(null);
  const [problem, setProblem] = useState(null);
  const [notice, setNotice] = useState('');
  const [seconds, setSeconds] = useState(0);
  const [streams, setStreams] = useState([]);
  const [transcripts, setTranscripts] = useState([]);
  const [audioUrl, setAudioUrl] = useState('');
  const [retrying, setRetrying] = useState(false);
  const [logs, setLogs] = useState([]);
  const run = useRef({ id: 0 }); // the recorder and session in use

  const log = useCallback((line) => setLogs((all) => [...all.slice(-40), line]), []);

  useEffect(() => {
    let live = true;
    getAvailability().then((a) => live && setAvailable(a));
    return () => { live = false; };
  }, []);

  const discard = useCallback(() => {
    const { recorder, session } = run.current;
    run.current = { id: run.current.id + 1 };
    session?.abort();
    recorder?.stop();
  }, []);
  useEffect(() => discard, [discard]);

  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl); }, [audioUrl]);

  useEffect(() => {
    onBusy(stage === 'starting' || stage === 'recording' || stage === 'finishing');
    return () => onBusy(false);
  }, [stage, onBusy]);

  async function finish(id) {
    const current = run.current;
    if (current.id !== id || current.finishing) return;
    current.finishing = true;
    setStage('finishing');
    const { blob } = await current.recorder.stop();
    const results = await current.session.stop();
    if (run.current.id !== id) return;
    setTranscripts(results);
    setAudioUrl(URL.createObjectURL(blob));
    setStage('review');
  }

  async function record() {
    stopSpeaking();
    setProblem(null);
    setNotice('');
    if (!microphoneSupported()) return setProblem('unsupported');
    discard();
    const id = run.current.id;
    setStage('starting');
    setSeconds(0);
    setStreams([]);
    setTranscripts([]);
    setAudioUrl('');
    setLogs([]);
    try {
      const keys = available ?? await getAvailability();
      setAvailable(keys);
      // With no answer from the server, still try: the recording is kept either way.
      const session = createSession({
        mode,
        available: keys.offline ? { sarvam: true, whisper: false } : keys,
        onUpdate: (next) => run.current.id === id && setStreams(next),
        log: (line) => run.current.id === id && log(line),
      });
      // Audio that arrives before the session has started is held back.
      const early = [];
      let started = false;
      const recorder = await createRecorder({
        onChunk: (chunk, samples) => {
          if (run.current.id !== id) return;
          if (started) session.sendAudio(chunk);
          else early.push(chunk);
          setSeconds(samples / SAMPLE_RATE);
        },
        onLimit: () => finish(id),
      });
      if (run.current.id !== id) return recorder.stop();
      run.current = { id, recorder, session };
      session.start();
      started = true;
      early.forEach((c) => session.sendAudio(c));
      setStage('recording');
    } catch (error) {
      if (run.current.id !== id) return undefined;
      log(`microphone: ${error.name} ${error.message}`);
      setProblem(problemFor(error));
      setStage('prompt');
    }
    return undefined;
  }

  async function retry() {
    const { session, id } = run.current;
    setRetrying(true);
    const result = await session.retry();
    if (run.current.id !== id) return;
    if (result) setTranscripts([result]);
    setRetrying(false);
  }

  function reset(message) {
    discard();
    setAudioUrl('');
    setTranscripts([]);
    setStreams([]);
    setRetrying(false);
    setNotice(message);
    setStage('prompt');
  }

  const compare = mode === 'compare';
  const recording = stage === 'recording' || stage === 'finishing';

  return (
    <>
      {(stage === 'prompt' || stage === 'starting') && (
        <RecordPrompt problem={problem} notice={notice} busy={stage === 'starting'} onRecord={record} onBack={onBack} />
      )}
      {recording && (
        <RecordingScreen
          seconds={seconds}
          analyser={run.current.recorder.analyser}
          streams={streams}
          compare={compare}
          finishing={stage === 'finishing'}
          onDone={() => finish(run.current.id)}
        />
      )}
      {stage === 'review' && (
        <TranscriptReview
          transcripts={transcripts}
          audioUrl={audioUrl}
          compare={compare}
          retrying={retrying}
          onRetry={retry}
          onAgain={() => reset('')}
          onDelete={() => reset('Your recording is deleted.')}
        />
      )}
      {debugEnabled() && (
        <DebugPanel
          mode={mode}
          onMode={(m) => { saveMode(m); setMode(m); }}
          locked={stage !== 'prompt' && stage !== 'review'}
          available={available}
          transcripts={transcripts}
          logs={logs}
        />
      )}
    </>
  );
}
