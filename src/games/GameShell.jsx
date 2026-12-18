// One shared shell for every game: Notice → Discover → Understand → Say it, one step on screen at a time.
// It owns the recorder, hints, voice, checking and Skip. Each game only draws its own scene.
import { useEffect, useRef, useState } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import data from '../data/characters.json';
import { checkRound, fetchSpeech, loadGame, logEvent, nextGame, setGameStatus } from '../services/analysis.js';
import { createRecorder, microphoneSupported } from '../services/audio/recorder.js';
import { joinPcm, pcmToWav } from '../services/audio/wav.js';
import { stopSpeaking } from '../utils/speak.js';
import { playSegments } from '../utils/voice.js';
import { SCENES } from './scenes.js';

const LANG_KEY = 'didi-explain-lang';
const STEPS = ['notice', 'discover', 'understand', 'say'];
const WORDS = {
  en: {
    back: 'Back', hint: 'Hint', skip: 'Skip', hear: 'Hear it', slow: 'Hear it slowly', next: 'Next', go: "Let's go",
    record: 'Say it', stop: 'Stop', again: 'Try again', moveOn: "Let's move on, you did well", listening: 'Listening… press Stop when you finish.',
    checking: 'Listening to you…', canSay: 'What you can say now', recordAgain: 'Record my answer again', done: 'Done for now',
    skipped: "That's okay. You can skip any game, no problem at all.", why: 'Why', step: ['Notice', 'Discover', 'Understand', 'Say it'],
    loading: 'Setting up your game…', yourTurn: 'Your turn',
  },
  hi: {
    back: 'वापस', hint: 'संकेत', skip: 'छोड़ें', hear: 'सुनिए', slow: 'धीरे सुनिए', next: 'आगे', go: 'चलिए',
    record: 'बोलिए', stop: 'रोकें', again: 'फिर से', moveOn: 'चलिए आगे बढ़ें, आपने अच्छा किया', listening: 'सुन रही हूँ… पूरा होने पर "रोकें" दबाएँ।',
    checking: 'आपको सुन रही हूँ…', canSay: 'अब आप यह कह सकती हैं', recordAgain: 'मेरा जवाब फिर से रिकॉर्ड करें', done: 'अभी के लिए बस',
    skipped: 'कोई बात नहीं। आप कोई भी खेल छोड़ सकती हैं।', why: 'क्यों', step: ['देखिए', 'खोजिए', 'समझिए', 'बोलिए'],
    loading: 'आपका खेल तैयार हो रहा है…', yourTurn: 'अब आपकी बारी',
  },
};

/** Extra spoken steps after the main one: a new situation, another time, another person. */
export function followUps(round) {
  const out = [];
  if (round.situation) out.push({ step: 'situation', prompt: round.situation.question, target: round.situation.target, starter: round.situation.focus });
  if (round.second) out.push({ step: 'second', prompt: round.second.question, prompt_hi: round.second.question_hi, time: round.second.time, target: round.second.target });
  (round.more ?? []).forEach((m, i) => out.push({ step: String(i), prompt: m.question, target: m.target, speaker: m.speaker, options: m.options, answer: m.answer, discover: true }));
  return out;
}

function startLang() {
  try {
    return sessionStorage.getItem(LANG_KEY) === 'hi' ? 'hi' : 'en';
  } catch {
    return 'en';
  }
}

export default function GameShell({ gameId, onClose, onRecordAgain, onNext }) {
  const { character, selectedTone } = useCoach();
  const [content, setContent] = useState(null);
  const [lang, setLang] = useState(startLang);
  const [step, setStep] = useState('notice');
  const [index, setIndex] = useState(0);
  const [follow, setFollow] = useState(-1);
  const [tries, setTries] = useState(0);
  const [result, setResult] = useState(null);
  const [hint, setHint] = useState(false);
  const [rec, setRec] = useState('idle'); // idle | recording | checking
  const [playing, setPlaying] = useState('');
  const [said, setSaid] = useState([]);
  const [skipped, setSkipped] = useState(false);
  const [next, setNext] = useState(null); // the next game from the same recording
  const recorder = useRef(null);
  const player = useRef(null);
  const heading = useRef(null);
  const w = WORDS[lang];

  useEffect(() => {
    let live = true;
    loadGame(gameId)
      .then((c) => { if (live) { setContent(c); setGameStatus(gameId, 'playing'); } })
      .catch(() => live && onClose('failed'));
    return () => { live = false; };
  }, [gameId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { player.current?.stop(); recorder.current?.recorder.stop(); }, []);
  useEffect(() => { heading.current?.focus(); }, [step, index, follow]);

  if (!content) return <section className="game game-loading"><p role="status">{w.loading}</p></section>;

  const Scene = SCENES[content.game];
  const round = content.rounds[index];
  const extras = followUps(round);
  const current = follow >= 0 ? extras[follow] : null;
  const target = current ? current.target : round.target;
  const beginner = content.level !== 'confident';
  const tone = data.tones.find((t) => t.id === selectedTone);

  function chooseLang(next) {
    setLang(next);
    try { sessionStorage.setItem(LANG_KEY, next); } catch { /* this screen only */ }
  }

  async function hear(part, speed = 'normal') {
    stopSpeaking();
    player.current?.stop();
    if (rec !== 'idle') return; // only one recording or voice at a time
    const text = part === 'reason' ? (lang === 'hi' ? round.reason_hi : round.reason_en) : target;
    const segLang = part === 'reason' ? lang : 'en';
    setPlaying(`${part}-${speed}`);
    player.current = playSegments([{ text, lang: segLang, role: part === 'target' ? 'target' : 'explanation' }], {
      speed,
      rate: tone?.rate,
      pitch: tone?.pitch,
      fetchAudio: () => fetchSpeech({
        game_id: gameId, round: index, step: current?.step ?? '', part, lang: segLang, speed,
        character_id: character.id, tone: selectedTone,
      }),
      log: (line) => console.info(line), // eslint-disable-line no-console
    });
    await player.current.done;
    setPlaying('');
  }

  async function startRecording() {
    if (!microphoneSupported()) return;
    player.current?.stop();
    stopSpeaking();
    setResult(null);
    const chunks = [];
    try {
      const r = await createRecorder({ onChunk: (c) => chunks.push(c), onLimit: () => stopRecording() });
      recorder.current = { recorder: r, chunks };
      setRec('recording');
    } catch {
      setResult({ ok: false, caught: false, message: w.listening });
    }
  }

  async function stopRecording() {
    const r = recorder.current;
    if (!r) return;
    recorder.current = null;
    setRec('checking');
    await r.recorder.stop();
    try {
      const out = await checkRound(gameId, index, current?.step ?? '', pcmToWav(joinPcm(r.chunks)));
      setResult(out);
      if (out.caught) setTries((t) => t + 1);
      // For her own answers, keep what she said; for set sentences, the sentence.
      const kept = (current ? current.target : round.check === 'open' ? out.heard : target) || target;
      if (out.ok) setSaid((s) => (s.includes(kept) ? s : [...s, kept]));
    } catch {
      setResult({ ok: false, caught: false, message: "I didn't catch that. Could you say it once more?", message_hi: 'मैं सुन नहीं पाई। क्या आप एक बार और बोलेंगी?' });
    }
    setRec('idle');
  }

  function advance() {
    setResult(null);
    setTries(0);
    setHint(false);
    if (follow + 1 < extras.length) {
      const next = extras[follow + 1];
      setFollow(follow + 1);
      setStep(next.discover ? 'discover' : 'say');
      return;
    }
    if (index + 1 < content.rounds.length) {
      setIndex(index + 1);
      setFollow(-1);
      setStep('discover');
      return;
    }
    finish('done');
  }

  // After a game ends, the next game from the same recording is ready to play (up to 3 in all).
  async function finish(status) {
    setStep('end');
    await setGameStatus(gameId, status);
    try {
      const out = await nextGame(content.attempt);
      if (out.invitation && out.invitation.game_id !== gameId) {
        setNext(out.invitation);
        loadGame(out.invitation.game_id).catch(() => {});
      }
    } catch { /* no next game */ }
  }

  function skip() {
    player.current?.stop();
    setSkipped(true);
    finish('skipped');
  }

  function showHint() {
    setHint((h) => !h);
    if (!hint) logEvent('game_hint', null, { strategy: content.game, hint_type: content.level });
  }

  const stepIndex = STEPS.indexOf(step);
  const message = result && (lang === 'hi' ? result.message_hi : result.message);

  return (
    <section className={`game game-${content.game}`} aria-labelledby="game-title">
      <header className="game-bar">
        <button type="button" className="game-chip" onClick={() => { player.current?.stop(); onClose('back'); }}>← {w.back}</button>
        <h1 id="game-title">
          {lang === 'hi' ? content.title_hi : content.title}
          {content.total > 1 && <small className="game-count">{lang === 'hi' ? `खेल ${content.position} / ${content.total}` : `Game ${content.position} of ${content.total}`}</small>}
        </h1>
        <div className="game-lang" role="group" aria-label="Explain in">
          <button type="button" className="game-chip" aria-pressed={lang === 'en'} onClick={() => chooseLang('en')}>EN</button>
          <button type="button" className="game-chip" aria-pressed={lang === 'hi'} onClick={() => chooseLang('hi')}>हिं</button>
        </div>
      </header>

      {step !== 'end' && (
        <ol className="game-steps" aria-label="Steps">
          {w.step.map((label, i) => <li key={label} aria-current={i === stepIndex ? 'step' : undefined}>{label}</li>)}
        </ol>
      )}

      <div className="game-body">
        <h2 ref={heading} tabIndex={-1} className="sr-only">{step === 'end' ? w.canSay : w.step[stepIndex]}</h2>

        {(step === 'notice' || step === 'discover') && (
          <Scene
            key={`${index}-${follow}-${step}`}
            content={content}
            round={round}
            follow={current}
            step={step}
            lang={lang}
            beginner={beginner}
            hint={hint}
            said={said}
            onDiscover={() => { setHint(false); setStep(index === 0 && follow < 0 ? 'understand' : 'say'); }}
          />
        )}
        {step === 'notice' && <button type="button" className="game-main" onClick={() => setStep('discover')}>{w.go}</button>}

        {step === 'understand' && (
          <div className="game-panel">
            <p className="game-reason" lang={lang}>{lang === 'hi' ? round.reason_hi : round.reason_en}</p>
            <div className="game-row">
              <button type="button" className="game-chip" onClick={() => hear('reason')} disabled={!!playing}>{w.hear}</button>
              <button type="button" className="game-main" onClick={() => setStep('say')}>{w.next}</button>
            </div>
          </div>
        )}

        {step === 'say' && (
          <div className="game-panel">
            <Scene key={`say-${index}-${follow}`} content={content} round={round} follow={current} step="say" lang={lang} beginner={beginner}
              success={result?.ok} said={said} />
            {current?.prompt && <p className="game-prompt">{lang === 'hi' && current.prompt_hi ? current.prompt_hi : current.prompt}</p>}
            <p className="game-target">
              {round.check === 'open' && !current ? (round.starter
                ? <><em>{round.starter}</em> …</>
                : <em>{lang === 'hi' ? 'अपने शब्दों में जवाब दीजिए।' : 'Answer in your own words.'}</em>)
                : current?.step === 'situation' && !beginner ? <><strong>{current.starter}</strong> …</>
                  : <strong>{target}</strong>}
            </p>
            <div className="game-row">
              <button type="button" className="game-chip" onClick={() => hear('target')} disabled={!!playing || rec !== 'idle'}>
                {playing === 'target-normal' ? '…' : w.hear}
              </button>
              <button type="button" className="game-chip" onClick={() => hear('target', 'slow')} disabled={!!playing || rec !== 'idle'}>
                {playing === 'target-slow' ? '…' : w.slow}
              </button>
            </div>
            {rec === 'recording'
              ? <button type="button" className="game-main" onClick={stopRecording}>{w.stop}</button>
              : !result?.ok && (
                <button type="button" className="game-main" onClick={startRecording} disabled={rec === 'checking' || !!playing}>
                  {rec === 'checking' ? w.checking : result ? w.again : w.record}
                </button>
              )}
            {rec === 'recording' && <p role="status">{w.listening}</p>}
            {message && <p role="status" className="game-feedback">{message}{result.heard ? <> <span lang="en">“{result.heard}”</span></> : null}</p>}
            {result?.ok && <button type="button" className="game-main" onClick={advance}>{w.next}</button>}
            {!result?.ok && tries >= 2 && <button type="button" className="game-chip wide" onClick={advance}>{w.moveOn}</button>}
          </div>
        )}

        {step === 'end' && (
          <div className="game-panel game-end">
            <p className="game-reason">{skipped ? w.skipped : (lang === 'hi' ? content.finish_hi : content.finish_en)}</p>
            {said.length > 0 && (
              <>
                <h3>{w.canSay}</h3>
                <ul className="game-said">{said.map((s) => <li key={s}><span aria-hidden="true">✓</span> {s}</li>)}</ul>
              </>
            )}
            {next ? (
              <>
                <button type="button" className="game-main" onClick={() => onNext(next.game_id)}>
                  {lang === 'hi' ? `अगला खेल: ${next.title_hi}` : `Next game: ${next.title}`}
                  {next.total > 1 && <small className="game-count"> ({next.position} {lang === 'hi' ? 'में से' : 'of'} {next.total})</small>}
                </button>
                <button type="button" className="game-chip wide" onClick={onRecordAgain}>{w.recordAgain}</button>
              </>
            ) : <button type="button" className="game-main" onClick={onRecordAgain}>{w.recordAgain}</button>}
            <button type="button" className="game-chip wide" onClick={() => onClose(skipped ? 'skipped' : 'done')}>{w.done}</button>
          </div>
        )}

        {step !== 'end' && step !== 'notice' && (
          <div className="game-tools">
            <button type="button" className="game-chip" aria-expanded={hint} onClick={showHint}>💡 {w.hint}</button>
            <button type="button" className="game-chip" onClick={skip}>{w.skip}</button>
          </div>
        )}
        {hint && step !== 'end' && (
          <p className="game-hint" role="status">
            {round.hint_en}
            {(beginner || lang === 'hi') && <span lang="hi"> · {round.hint_hi}</span>}
          </p>
        )}
      </div>
    </section>
  );
}
