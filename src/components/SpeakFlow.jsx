// Prompt, recording and review. Leaving this flow discards the recording.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import { createRecorder, microphoneSupported } from '../services/audio/recorder.js';
import { SAMPLE_RATE } from '../services/audio/wav.js';
import { forgetRecording, getAvailability, postReconcile, sessionId } from '../services/transcription/api.js';
import { createSession } from '../services/transcription/session.js';
import { debugEnabled, getMode, saveMode } from '../services/transcription/settings.js';
import { stopSpeaking } from '../utils/speak.js';
import { analyseAttempt, deleteAttempt, learnerId } from '../services/analysis.js';
import demos from '../data/demoTranscripts.json';
import Dashboard from './Dashboard.jsx';
import FeedbackCards from './FeedbackCards.jsx';
import FullAnswer from './FullAnswer.jsx';
import GameShell from '../games/GameShell.jsx';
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
  const [stage, setStage] = useState('prompt'); // prompt | starting | recording | finishing | review | feedback
  const [mode, setMode] = useState(getMode);
  const [available, setAvailable] = useState(null);
  const [problem, setProblem] = useState(null);
  const [notice, setNotice] = useState('');
  const [seconds, setSeconds] = useState(0);
  const [streams, setStreams] = useState([]);
  const [transcripts, setTranscripts] = useState([]);
  const [audioUrl, setAudioUrl] = useState('');
  const [audioBlob, setAudioBlob] = useState(null);
  const [gameId, setGameId] = useState(null);
  const [gameState, setGameState] = useState(null); // null | played | failed
  const { character, selectedTone } = useCoach();
  const who = { character_id: character.id, tone: selectedTone };
  const [retrying, setRetrying] = useState(false);
  const [logs, setLogs] = useState([]);
  const [analysis, setAnalysis] = useState(null); // { result, demo }
  const [thinking, setThinking] = useState(false);
  const [feedbackError, setFeedbackError] = useState('');
  const [answers, setAnswers] = useState({});
  const [provider, setProvider] = useState('auto');
  const run = useRef({ id: 0 }); // the recorder and session in use
  const early = useRef(null); // feedback started as soon as the words are shown: { id, promise, seen }

  const log = useCallback((line) => setLogs((all) => [...all.slice(-40), line]), []);

  useEffect(() => {
    let live = true;
    getAvailability().then((a) => live && setAvailable(a));
    return () => { live = false; };
  }, []);

  const dropEarly = useCallback(() => {
    // Feedback she never opened is not kept.
    const pending = early.current;
    early.current = null;
    if (pending && !pending.seen) pending.promise.then((r) => r.result && deleteAttempt(r.result.attempt_id));
  }, []);

  const discard = useCallback(() => {
    dropEarly();
    const { recorder, session } = run.current;
    run.current = { id: run.current.id + 1 };
    session?.abort();
    recorder?.stop();
  }, [dropEarly]);
  useEffect(() => discard, [discard]);

  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl); }, [audioUrl]);

  useEffect(() => {
    onBusy(stage === 'starting' || stage === 'recording' || stage === 'finishing' || stage === 'game');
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
    setAudioBlob(blob);
    setStage('review');
    const words = results[0];
    if (words?.upload && words.fullText) {
      // Start the coach now, so the cards are ready (or nearly) when she asks.
      const ask = (saved) => analyseAttempt(saved
        ? { recording_id: saved.recording_id, confirmed_transcript: words.fullText, provider, ...who }
        : { transcript: words.fullText, provider, ...who })
        .then((result) => ({ result, demo: saved ? false : 'words' }));
      const promise = words.upload
        .then((saved) => { if (saved) setTranscripts((all) => all.map((t, i) => (i ? t : { ...t, saved }))); return saved; })
        // Feedback from the stream copy; if the server lost it, upload the audio and ask again.
        .then((saved) => ask(saved).catch((error) => (saved?.fallback
          ? saved.fallback().then((uploaded) => { log(`stream copy missing (${error.message}), uploaded instead`); return ask(uploaded); })
          : Promise.reject(error))))
        .catch((error) => {
          log(`feedback: ${error.message}`);
          return { error };
        });
      early.current = { id, promise, seen: false };
    }
  }

  async function record() {
    stopSpeaking();
    setProblem(null);
    setNotice('');
    if (!microphoneSupported()) return setProblem('unsupported');
    discard();
    const id = run.current.id;
    setAnalysis(null);
    setAnswers({});
    setFeedbackError('');
    setThinking(false);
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
        reconcile: postReconcile,
        available: keys.offline ? { sarvam: true, whisper: false } : keys,
        quick: !keys.cross_check,
        streamQuery: { session: sessionId, learner: learnerId(), character: character.id, tone: selectedTone, provider },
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

  async function openEarly() {
    const { id } = run.current;
    const pending = early.current;
    pending.seen = true;
    setThinking(true);
    setFeedbackError('');
    const ready = await pending.promise;
    if (run.current.id !== id) return;
    setThinking(false);
    if (ready.error) {
      early.current = null; // a press on the button again starts over
      setFeedbackError('Feedback is not ready just now. Your recording is safe, so you can try again.');
      return;
    }
    setAnalysis(ready);
    setStage('feedback');
  }

  async function feedback(body, demo) {
    const { id } = run.current;
    setThinking(true);
    setFeedbackError('');
    try {
      const result = await analyseAttempt({ ...who, ...body, provider });
      if (run.current.id !== id) return;
      setAnalysis({ result, demo });
      setStage('feedback');
    } catch (error) {
      if (run.current.id !== id) return;
      log(`feedback: ${error.message}`);
      setFeedbackError('Feedback is not ready just now. Your recording is safe, so you can try again.');
    }
    setThinking(false);
  }

  function reset(message) {
    dropEarly();
    setGameId(null);
    setGameState(null);
    setAnalysis(null);
    setAnswers({});
    setFeedbackError('');
    setThinking(false);
    discard();
    setAudioUrl('');
    setAudioBlob(null);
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
      {stage === 'prompt' && (
        <div className="demo-row">
          {demos.map((d) => (
            <button key={d.id} type="button" className="secondary" disabled={thinking} onClick={() => feedback({ demo_id: d.id }, true)}>
              Load demo: {d.label}
            </button>
          ))}
          {feedbackError && <p role="alert">{feedbackError}</p>}
        </div>
      )}
      {stage === 'feedback' && (
        <FeedbackCards
          result={analysis.result}
          demo={analysis.demo}
          audioBlob={audioBlob}
          gameState={gameState}
          onPlay={(id) => { setGameId(id); setStage('game'); }}
          onFullAnswer={() => setStage('answer')}
          onDeleteAll={() => { forgetRecording(); reset('All your recordings and attempts are deleted.'); }}
          onAgain={() => reset('')}
          onDone={() => (analysis.demo === true ? reset('') : onBack())}
          onDelete={async () => {
            await deleteAttempt(analysis.result.attempt_id);
            forgetRecording();
            reset('Your attempt is deleted.');
          }}
        />
      )}
      {stage === 'answer' && (
        <FullAnswer result={analysis.result} demo={analysis.demo} onBack={() => setStage('feedback')} />
      )}
      {stage === 'game' && (
        <GameShell
          key={gameId}
          gameId={gameId}
          onNext={(id) => setGameId(id)}
          onRecordAgain={() => reset('')}
          onClose={(outcome) => { setGameState(outcome === 'failed' ? 'failed' : 'played'); setStage('feedback'); }}
        />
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
          onDelete={() => { forgetRecording(); reset('Your recording is deleted.'); }}
          onConfirm={(text, chosen) => {
            setAnswers(chosen);
            setTranscripts((all) => all.map((t) => (t.result ? { ...t, result: { ...t.result, learner_confirmed_transcript: text } } : t)));
          }}
          thinking={thinking}
          feedbackError={feedbackError}
          onFeedback={transcripts[0]?.fullText
            ? () => (early.current ? openEarly() : transcripts[0].result
              ? feedback({ recording_id: transcripts[0].result.recording_id, answers }, false)
              : transcripts[0].saved
                ? feedback({ recording_id: transcripts[0].saved.recording_id, confirmed_transcript: transcripts[0].fullText }, false)
                : feedback({ transcript: transcripts[0].fullText }, 'words'))
            : undefined}
        />
      )}
      {debugEnabled() && analysis && stage !== 'game' && <Dashboard result={analysis.result} />}
      {debugEnabled() && stage !== 'game' && (
        <label className="debug">
          Feedback model{' '}
          <select value={provider} onChange={(e) => setProvider(e.target.value)}>
            {['auto', 'sarvam', 'gemini', 'sarvam30b', 'gptoss', 'compare'].map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
      )}
      {debugEnabled() && stage !== 'game' && (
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
