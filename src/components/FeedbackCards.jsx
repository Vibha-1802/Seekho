import { useEffect, useRef, useState } from 'react';
import { useCoach } from '../context/CoachContext.jsx';
import data from '../data/characters.json';
import { deleteAttempt, deleteEverything, fetchSpeech, loadGame, logEvent, setGameStatus } from '../services/analysis.js';
import {
  deleteAllRecordings, deleteRecording, getRecording, keepRecordings, saveRecording, setKeepRecordings,
} from '../services/recordings.js';
import { getFeedback } from '../utils/getFeedback.js';
import { stopSpeaking } from '../utils/speak.js';
import { playSegments } from '../utils/voice.js';
import Avatar from './Avatar.jsx';
import SayItWithMe from './SayItWithMe.jsx';

const LANG_KEY = 'didi-explain-lang';
const T = {
  en: {
    progress: "How far you've come", bridge: 'You knew what to say', tryThis: 'Try this', upgraded: 'Your answer, upgraded',
    next: 'One small next step', hear: 'Hear it', slow: 'Slow', normal: 'Normal', thenNow: 'Then vs now', hide: 'Hide then vs now',
    first: 'Your first try', now: 'Now', play: 'Play', fits: 'Nice, that fits too!', yourHindi: 'Your Hindi, in English',
    keep: 'Keep my recordings on this device so I can listen to my first try.', deleteAll: 'Delete all my recordings',
  },
  hi: {
    progress: 'आप कितना आगे आईं', bridge: 'आपको पता था क्या कहना है', tryThis: 'ऐसे कहकर देखें', upgraded: 'आपका जवाब, अंग्रेज़ी में',
    next: 'अगला छोटा कदम', hear: 'सुनिए', slow: 'धीरे', normal: 'सामान्य', thenNow: 'पहले और अब', hide: 'पहले और अब छिपाएँ',
    first: 'आपकी पहली कोशिश', now: 'अब', play: 'सुनें', fits: 'बढ़िया, यह भी सही बैठता है!', yourHindi: 'आपकी हिंदी, अंग्रेज़ी में',
    keep: 'मेरी रिकॉर्डिंग इसी फ़ोन पर रखें, ताकि मैं अपनी पहली कोशिश सुन सकूँ।', deleteAll: 'मेरी सारी रिकॉर्डिंग हटाएँ',
  },
};

function startLang(result) {
  try {
    const saved = sessionStorage.getItem(LANG_KEY);
    if (saved === 'en' || saved === 'hi') return saved;
  } catch { /* no storage */ }
  const hindi = result.mathematical_speech_analysis?.metrics?.hindi_ratio?.value;
  return hindi !== null && hindi !== undefined && hindi >= 50 ? 'hi' : 'en';
}

// The sentence with her often-used word swapped for the chosen one (her own word is always an option).
function withWord(sentence, word, chosen) {
  const at = sentence.search(new RegExp(`\\b${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'i'));
  if (at < 0) return sentence;
  return <>{sentence.slice(0, at)}<mark>{chosen}</mark>{sentence.slice(at + word.length)}</>;
}

// One card's segments as text: English targets bold, her own Hindi words exactly as spoken.
function Segments({ items }) {
  return (
    <p>
      {items.filter((s) => s.role !== 'pause').map((s, i) => (
        <span key={i} lang={s.lang === 'hi' ? 'hi' : 'en'}>
          {s.role === 'target' ? <strong>{s.text}</strong> : s.text}{' '}
        </span>
      ))}
    </p>
  );
}

function Highlighted({ tokens, fallback }) {
  if (!tokens?.length) return <p>{fallback}</p>;
  return <p>{tokens.map((t, i) => <span key={i} className={t.lang === 'hindi' ? 'hl-hindi' : undefined}>{t.text} </span>)}</p>;
}

function ThenNow({ view, words, attemptId }) {
  const [clips, setClips] = useState({});
  useEffect(() => {
    let live = true;
    Promise.all([view.then.id, view.now.id].map((id) => getRecording(id).then((b) => [id, b])))
      .then((pairs) => live && setClips(Object.fromEntries(pairs.filter(([, b]) => b))));
    return () => { live = false; };
  }, [view.then.id, view.now.id, attemptId]);
  const side = (label, part) => (
    <div className="fb-card then-now-side">
      <h3>{label}</h3>
      <Highlighted tokens={part.token_langs} fallback={part.confirmed_transcript || part.reconciled_transcript} />
      {part.hindi_parts?.length > 0 && (
        <>
          <p><em>{words.yourHindi}:</em></p>
          <ul>{part.hindi_parts.map((h) => <li key={h.hindi}><span lang="hi">{h.hindi}</span> → <strong>{h.english}</strong></li>)}</ul>
        </>
      )}
      {clips[part.id] && <audio controls src={URL.createObjectURL(clips[part.id])} preload="metadata" aria-label={`${words.play}: ${label}`} />}
    </div>
  );
  return <div className="then-now">{side(words.first, view.then)}{side(words.now, view.now)}</div>;
}

export default function FeedbackCards({ result, demo, audioBlob, onAgain, onDelete, onDone, onDeleteAll, onPlay, onFullAnswer, gameState }) {
  const { character, selectedTone, setSelectedTone } = useCoach();
  const [simple, setSimple] = useState(false);
  const [lang, setLang] = useState(() => startLang(result));
  const [speed, setSpeed] = useState('normal');
  const [voiceNote, setVoiceNote] = useState('');
  const [playing, setPlaying] = useState('');
  const [showThenNow, setShowThenNow] = useState(false);
  const [keep, setKeep] = useState(keepRecordings);
  const [gaps, setGaps] = useState({});
  const [later, setLater] = useState(false);
  // If the answer could not be followed, she is asked to try again instead of being given a game.
  const [unclear, setUnclear] = useState(() => demo !== true && result.answer_check?.understood === false);
  const invite = result.games?.invitation;
  // One calm page: strength, progress and ONE game. Without a game (or if it cannot load), the cards come back.
  const calm = Boolean(invite) && gameState !== 'failed';
  const showInvite = calm && !later && gameState !== 'played';
  const player = useRef(null);
  const cards = result.feedback;
  const segs = cards.segments?.[lang] ?? {};
  const words = T[lang];
  const hindi = lang === 'hi';
  const fix = cards.try_this;
  const base = fix ? `${cards.strength} Try '${fix.suggested}' instead of '${fix.original}'.` : cards.strength;
  const voiced = getFeedback(character.id, selectedTone, base);
  const why = fix && (simple ? fix.why_simple || '' : fix.why);
  const opener = character.tones[selectedTone]?.opener ?? '';
  const progress = cards.progress;
  const practice = cards.practice;
  const view = result.progress_comparison?.then_vs_now;

  useEffect(() => {
    logEvent('exercise_completed', result.attempt_id);
    logEvent('retry_offered', result.attempt_id);
    const concept = result.english_grammar_analysis.patterns?.find((p) => p.occurrences.some((o) => o.original === fix?.original));
    if (fix) logEvent('strategy_delivered', result.attempt_id, { strategy: 'direct_explanation', concept_id: concept?.id });
    if (cards.bridge) logEvent('strategy_delivered', result.attempt_id, { strategy: 'hindi_to_english_scaffolding' });
    if (practice?.kind === 'sentence_building') logEvent('strategy_delivered', result.attempt_id, { strategy: 'example_based' });
    if (practice?.kind === 'repetition' || practice?.kind === 'stumbles') logEvent('strategy_delivered', result.attempt_id, { strategy: 'example_based' });
    if (demo !== true && keepRecordings()) saveRecording(result.attempt_id, audioBlob);
    if (invite) loadGame(invite.game_id).catch(() => {}); // content is ready before she taps Play
  }, [result.attempt_id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { player.current?.stop(); }, []);

  function chooseLang(next) {
    setLang(next);
    try { sessionStorage.setItem(LANG_KEY, next); } catch { /* lasts for this screen */ }
  }

  async function hear(card, onlyTargets = false) {
    stopSpeaking();
    player.current?.stop();
    const items = (segs[card] ?? []).map((s, index) => ({ ...s, index })).filter((s) => !onlyTargets || s.role === 'target');
    if (!items.length) return;
    setVoiceNote('');
    setPlaying(card);
    const tone = data.tones.find((t) => t.id === selectedTone);
    player.current = playSegments(items, {
      speed,
      rate: tone?.rate,
      pitch: tone?.pitch,
      fetchAudio: (i) => fetchSpeech({
        attempt_id: result.attempt_id, character_id: character.id, tone: selectedTone, card, lang, index: items[i].index, speed,
      }),
      log: (line) => console.info(line), // eslint-disable-line no-console
      onFallback: () => setVoiceNote(hindi ? 'इस बार फ़ोन की आवाज़ इस्तेमाल हो रही है।' : 'Using your phone’s voice this time.'),
    });
    await player.current.done;
    setPlaying('');
  }

  const HearButton = ({ card }) => segs[card]?.length ? (
    <button type="button" className="secondary" onClick={() => hear(card)} disabled={playing === card}>
      {playing === card ? '…' : words.hear}
    </button>
  ) : null;

  function toggleKeep(on) {
    setKeep(on);
    setKeepRecordings(on);
    if (on && demo !== true) saveRecording(result.attempt_id, audioBlob, { enabled: true });
  }

  return (
    <section className="speak" aria-labelledby="feedback-title">
      {unclear && (
        <div className="answer-check" role="dialog" aria-modal="true" aria-labelledby="answer-check-title">
          <div className="answer-check-box">
            <h2 id="answer-check-title">{hindi ? 'चलिए एक बार और कोशिश करें' : "Let's try that once more"}</h2>
            <p>{hindi ? 'मैं आपका जवाब ठीक से समझ नहीं पाई। क्या आप अपने बारे में कुछ पूरे वाक्यों में फिर से बताएँगी?'
              : "I couldn't quite follow that answer. Could you tell me about yourself again, in a few full sentences?"}</p>
            <p><strong>My name is … I am from … I like …</strong></p>
            {/* An attempt that could not be followed is not kept, so it never becomes her "first try". */}
            <button type="button" className="primary big" autoFocus onClick={async () => { await deleteAttempt(result.attempt_id).catch(() => {}); onAgain(); }}>{hindi ? 'फिर से रिकॉर्ड करें' : 'Record again'}</button>
            <button type="button" className="secondary" onClick={() => setUnclear(false)}>{hindi ? 'फिर भी फ़ीडबैक देखें' : 'See my feedback anyway'}</button>
          </div>
        </div>
      )}
      <Avatar character={character} expression="encouraging" className="avatar-large centred" />
      <h1 id="feedback-title">{hindi ? 'बहुत बढ़िया।' : 'Nicely done.'}</h1>

      <div className="lang-switch" role="group" aria-label="Explain in">
        <span>{hindi ? 'समझाएँ:' : 'Explain in:'}</span>
        <button type="button" className={lang === 'en' ? 'primary' : 'secondary'} aria-pressed={lang === 'en'} onClick={() => chooseLang('en')}>English</button>
        <button type="button" className={lang === 'hi' ? 'primary' : 'secondary'} aria-pressed={lang === 'hi'} onClick={() => chooseLang('hi')}>Hindi (हिंदी)</button>
      </div>
      <div className="lang-switch" role="group" aria-label="English phrase speed">
        <span>{hindi ? 'अंग्रेज़ी की रफ़्तार:' : 'English speed:'}</span>
        <button type="button" className={speed === 'normal' ? 'primary' : 'secondary'} aria-pressed={speed === 'normal'} onClick={() => setSpeed('normal')}>{words.normal}</button>
        <button type="button" className={speed === 'slow' ? 'primary' : 'secondary'} aria-pressed={speed === 'slow'} onClick={() => setSpeed('slow')}>{words.slow}</button>
      </div>

      {demo === true && <p>This is a typed demo. There is no recording behind it.</p>}
      {demo === 'words' && <p>Your coach read your words this time, so pauses and speed are not included.</p>}
      {result.llm.provider === null && <p>Your coach can only give short feedback right now.</p>}

      <div className="bubble coach">
        {hindi ? <Segments items={segs.strength ?? []} /> : <p>{voiced.praise}</p>}
        <div className="actions"><HearButton card="strength" /></div>
      </div>

      {progress && (
        <div className="fb-card fb-progress">
          <h2>{words.progress}</h2>
          {!progress.baseline && !hindi && <p>{opener}</p>}
          {progress.baseline
            ? <Segments items={segs.progress ?? []} />
            : (
              <ul className="wins">
                {(progress.wins.length ? progress.wins : progress.effort).map((w) => (
                  <li key={w.type + w.text}>
                    <span className="tick" aria-hidden="true">✓</span>
                    {hindi ? <Segments items={w.hi} /> : <p>{w.text}</p>}
                  </li>
                ))}
                {progress.bigger_sentences && (
                  <li><span className="tick" aria-hidden="true">🌱</span>
                    <p>{hindi ? 'इस बार आपने बड़े वाक्य बोलने की कोशिश की। अंग्रेज़ी ऐसे ही बढ़ती है।' : 'You tried bigger sentences this time. That is how English grows.'}</p>
                  </li>
                )}
              </ul>
            )}
          <div className="actions">
            <HearButton card="progress" />
            {view && (
              <button type="button" className="secondary" aria-expanded={showThenNow} onClick={() => setShowThenNow((s) => !s)}>
                {showThenNow ? words.hide : words.thenNow}
              </button>
            )}
          </div>
          {showThenNow && view && <ThenNow view={view} words={words} attemptId={result.attempt_id} />}
        </div>
      )}

      {showInvite && (
        <div className="fb-card fb-invite">
          <h2>{hindi ? 'क्या आप एक खेल खेलना चाहेंगी?' : 'Would you like to play a game?'}</h2>
          <p><strong>{hindi ? invite.title_hi : invite.title}</strong>{invite.total > 1 && <small> · {hindi ? `इस रिकॉर्डिंग से ${invite.total} खेल, एक-एक करके` : `${invite.total} short games from this recording, one at a time`}</small>}</p>
          <p>{hindi ? invite.why_hi : invite.why}</p>
          <div className="actions">
            <button type="button" className="primary" onClick={() => onPlay(invite.game_id)}>{hindi ? 'खेलें' : 'Play'}</button>
            <button type="button" className="secondary" onClick={() => { setLater(true); setGameStatus(invite.game_id, 'later'); }}>
              {hindi ? 'बाद में' : 'Maybe later'}
            </button>
          </div>
        </div>
      )}
      {calm && (
        <button type="button" className="secondary" onClick={onFullAnswer}>{hindi ? 'मेरा पूरा जवाब देखें' : 'See my full answer'}</button>
      )}

      {!calm && cards.bridge && (
        <div className="fb-card">
          <h2>{words.bridge}</h2>
          <p lang="hi">{cards.bridge.hindi}</p>
          <p><strong>{cards.bridge.english}</strong></p>
          <div className="actions"><HearButton card="bridge" /></div>
        </div>
      )}

      {!calm && fix && (
        <div className="fb-card fb-try">
          <h2>{words.tryThis}</h2>
          {hindi ? <Segments items={segs.try_this ?? []} /> : (
            <>
              <p>{voiced.tryText}</p>
              {why && <p>{why}</p>}
            </>
          )}
          <div className="actions"><HearButton card="try_this" /></div>
          {demo !== true && <SayItWithMe target={fix.suggested} hindi={hindi} onListen={() => hear('try_this', true)} />}
        </div>
      )}

      {!calm && cards.upgraded && (
        <div className="fb-card">
          <h2>{words.upgraded}</h2>
          <p><strong>{cards.upgraded}</strong></p>
          <div className="actions"><HearButton card="upgraded" /></div>
          {demo !== true && <SayItWithMe target={cards.upgraded} hindi={hindi} onListen={() => hear('upgraded', true)} />}
        </div>
      )}

      {!calm && (
      <div className="fb-card">
        <h2>{practice ? (hindi ? practice.title_hi : practice.title) : words.next}</h2>
        {practice ? (
          <>
            <p>{hindi ? practice.intro_hi : practice.intro}</p>
            <ul className="practice">
              {practice.items.map((item, i) => (
                <li key={i}>
                  {item.options ? (
                    <>
                      <p><strong>{withWord(item.sentence, item.word, gaps[i] ?? item.word)}</strong></p>
                      <div className="actions" role="group" aria-label={hindi ? 'और शब्द जो सही बैठते हैं' : 'Other words that fit'}>
                        {item.options.map((o) => (
                          <button key={o} type="button" className={(gaps[i] ?? item.word) === o ? 'primary' : 'secondary'}
                            aria-pressed={(gaps[i] ?? item.word) === o} onClick={() => setGaps((g) => ({ ...g, [i]: o }))}>{o}</button>
                        ))}
                      </div>
                      {gaps[i] && gaps[i] !== item.word && <p role="status">{words.fits}</p>}
                    </>
                  ) : item.hindi ? (
                    <p><span lang="hi">{item.hindi}</span> → <strong>{item.say}</strong></p>
                  ) : item.then ? (
                    <p><strong>{item.say}</strong> <em>{hindi ? '(साँस)' : '(breath)'}</em> <strong>{item.then}</strong></p>
                  ) : (
                    <>
                      <p><strong>{item.say}</strong></p>
                      {practice.kind === 'stumbles' && i === 0 && demo !== true && <SayItWithMe target={item.say} hindi={hindi} />}
                    </>
                  )}
                </li>
              ))}
            </ul>
          </>
        ) : (
          hindi ? <Segments items={segs.practice ?? []} /> : <p>{simple ? cards.next_step_simple : cards.next_step}</p>
        )}
        <div className="actions"><HearButton card="practice" /></div>
      </div>
      )}
      {voiceNote && <p role="status">{voiceNote}</p>}
      <p>{voiced.closer}</p>

      <button type="button" className="secondary" disabled={simple} onClick={() => { setSimple(true); setSelectedTone('gentle'); }}>
        {simple ? 'Gentle tone is on' : 'Too hard?'}
      </button>
      {demo !== true && (
        <button type="button" className="primary big" onClick={() => { logEvent('retry_accepted', result.attempt_id); onAgain(); }}>
          Try it again
        </button>
      )}
      <button type="button" className="secondary" onClick={() => { if (demo !== true) logEvent('retry_declined', result.attempt_id); onDone(); }}>
        Not now
      </button>
      {demo !== true && (
        <label className="keep">
          <input type="checkbox" checked={keep} onChange={(e) => toggleKeep(e.target.checked)} /> {words.keep}
        </label>
      )}
      <button type="button" className="secondary" onClick={async () => { await deleteRecording(result.attempt_id); onDelete(); }}>Delete my attempt</button>
      <button type="button" className="secondary" onClick={async () => { await deleteAllRecordings(); await deleteEverything().catch(() => {}); onDeleteAll(); }}>
        {words.deleteAll}
      </button>
    </section>
  );
}
