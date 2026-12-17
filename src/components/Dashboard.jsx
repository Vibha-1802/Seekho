// Developer view (?debug=1). Learners never see this.
import { useEffect, useState } from 'react';
import { getAttempt } from '../services/analysis.js';

const TABS = ['Grammar', 'Math and speech', 'Hindi-English', 'Meaning', 'Behaviour', 'Progression', 'Patterns', 'Progress comparison', 'Practice', 'Games', 'Saved'];

const show = (v) => {
  if (v === null || v === undefined) return 'unavailable';
  if (typeof v === 'number') return Number.isInteger(v) ? v : v.toFixed(3);
  return typeof v === 'object' ? JSON.stringify(v) : String(v);
};

function Table({ head, rows }) {
  if (!rows.length) return <p>Nothing to show.</p>;
  return (
    <div className="dash-scroll">
      <table>
        <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={r[0] + i}>{r.map((c, j) => <td key={head[j]}>{show(c)}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

// Recomputed here, in the browser, from the inputs the server sent: a second, independent check.
function check(m) {
  if (m?.scale === undefined || m.value === null || m.value === undefined || !m.denominator) return '';
  const again = (m.scale * m.numerator) / m.denominator;
  return Math.abs(again - m.value) < 0.001 ? `✓ ${again.toFixed(3)}` : `✗ browser gets ${again.toFixed(3)}`;
}

const Metrics = ({ values }) => (
  <Table
    head={['Name', 'Value', 'Unit', 'Worked out with your numbers', 'Recheck', 'Status', 'Formula', 'From']}
    rows={Object.entries(values ?? {}).filter(([, m]) => m && typeof m === 'object' && 'value' in m)
      .map(([name, m]) => [name, m.value, m.unit ?? '', m.working ?? '', check(m), m.reason ?? m.status ?? '', m.method ?? '', m.source ?? ''])}
  />
);

const Raw = ({ title, value }) => (
  <details><summary>{title}</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>
);

function Progress({ progress }) {
  if (!progress || progress.baseline || !progress.records?.length) {
    return <p>First attempt: baseline only, no comparison. {progress?.message}</p>;
  }
  return (
    <>
      {progress.records.map((r) => (
        <div key={r.kind}>
          <h4>Against the {r.kind} attempt ({r.other})</h4>
          <Table head={['Measure', 'Then', 'Now', 'Change', 'Unit', 'Status']}
            rows={Object.entries(r.metrics).map(([k, m]) => [k, m.then, m.now, m.working ?? '', m.unit, m.reason ?? m.status])} />
          <Table head={['Grammar (by concept ID)', 'Concepts']} rows={[
            ['Corrected (had a chance, used correctly)', r.grammar.corrected.map((c) => `${c.id} (${c.phrase ?? ''})`).join(', ')],
            ['Still present', r.grammar.still_present.join(', ')],
            ['New', r.grammar.new.join(', ')],
            ['No comparable chance (not counted as learned)', r.grammar.no_comparable_opportunity.join(', ')],
            ['Pattern occurrences then → now', `${r.grammar.occurrences.then} → ${r.grammar.occurrences.now}`],
          ]} />
          <Table head={['Item', 'Value']} rows={[
            ['Fix from then', `${r.fix_from_then.status}: ${r.fix_from_then.phrase ?? ''} (${r.fix_from_then.evidence ?? r.fix_from_then.reason ?? ''})`],
            ['Completed English sentences', `${r.completed_english.then} of ${r.completed_english.attempted_then} → ${r.completed_english.now} of ${r.completed_english.attempted_now}`],
            ['English words', `${r.english_words.then} → ${r.english_words.now}`],
            ['New English words', `${r.vocabulary.new_english_words.join(', ')} (${r.vocabulary.note})`],
            ['Topics', `${r.topics.then.join(', ')} → ${r.topics.now.join(', ')}`],
          ]} />
          <Table head={['Hindi then', 'Now', 'Similarity', 'LLM: meaning kept', 'Verification', 'Counts as a win']}
            rows={r.hindi_to_english.map((h) => [h.then, h.now, h.similarity, h.llm_meaning_kept, h.verification, h.counts])} />
        </div>
      ))}
      <h4>Claims on the card (built in code) and the data behind each</h4>
      <Table head={['Shown', 'Type', 'Since', 'Text', 'Data']}
        rows={(progress.candidates ?? []).concat(progress.effort ?? []).map((c) => [
          (progress.wins ?? []).includes(c) || (progress.wins ?? []).some((w) => w.text === c.text) || (!progress.wins?.length && c.type === 'effort'),
          c.type, c.since, c.text, c.data])} />
      <p>Bigger sentences note: {String(progress.bigger_sentences)}</p>
    </>
  );
}

// Read back from the database, so you see what was really stored, not what the screen holds.
function Saved({ attemptId }) {
  const [saved, setSaved] = useState(null);
  const [problem, setProblem] = useState('');
  useEffect(() => {
    let live = true;
    getAttempt(attemptId).then((s) => live && setSaved(s)).catch((e) => live && setProblem(e.message));
    return () => { live = false; };
  }, [attemptId]);
  if (problem) return <p>Could not read it back: {problem} (deleted, or a demo).</p>;
  if (!saved) return <p>Reading from data/didi.db…</p>;
  return (
    <>
      <p>Attempt {saved.id}, saved {new Date(saved.created * 1000).toLocaleString()}. Audio is never saved.</p>
      <Table head={['Field', 'Saved value']} rows={[
        ['Transcript she saw', saved.confirmed_transcript],
        ['Sarvam final pass', saved.original_transcripts?.sarvam],
        ['Whisper', saved.original_transcripts?.whisper],
        ['Speaking rate (wpm)', saved.speaking_rate],
        ['Grammar concepts', (saved.patterns ?? []).map((p) => `${p.id} ×${p.count}`).join(', ')],
        ['Feedback shown', [saved.feedback?.strength, saved.feedback?.upgraded].filter(Boolean).join(' | ')],
      ]} />
      <h4>Speech numbers saved</h4>
      <Table head={['Name', 'Value']} rows={Object.entries(saved.speech_features ?? {})} />
      <h4>Support indices saved (internal)</h4>
      <Table head={['Index', 'Value']} rows={Object.entries(saved.indices ?? {})} />
      <Raw title="Everything saved for this attempt" value={saved} />
    </>
  );
}

function Timeline({ timeline }) {
  if (!timeline) return <p>No audio timeline for this attempt.</p>;
  const x = (s) => (s / timeline.duration) * 600;
  return (
    <figure>
      <svg viewBox="0 0 600 50" width="100%" role="img" aria-label="Speech, pauses and language switches over time">
        <rect x="0" y="10" width="600" height="20" fill="#e8e4f2" />
        {timeline.speech.map(([a, b]) => <rect key={a} x={x(a)} y="10" width={x(b - a)} height="20" fill="#5b45b0" />)}
        {timeline.pauses.map((p) => <rect key={p.start} x={x(p.start)} y="32" width={x(p.duration)} height="6" fill="#d99a2b" />)}
        {timeline.switches.map((s, i) => <line key={`${s}-${i}`} x1={x(s)} x2={x(s)} y1="2" y2="30" stroke="#1d8a5a" strokeWidth="2" />)}
      </svg>
      <figcaption>Purple: speech. Amber: pauses. Green lines: language switches. {timeline.duration.toFixed(1)}s.</figcaption>
    </figure>
  );
}

export default function Dashboard({ result }) {
  const [tab, setTab] = useState(0);
  const grammar = result.english_grammar_analysis;
  const math = result.mathematical_speech_analysis;
  const mix = result.hindi_english_analysis;
  const progress = result.learning_progression;

  const panels = [
    () => (
      <>
        <Table head={['Concept', 'Category', 'Count', 'Status', 'Reliability', 'Seen before', 'Examples']}
          rows={(grammar.patterns ?? []).map((p) => [p.id, p.category, p.count, p.status, p.evidence_reliability, p.seen_before,
            p.occurrences.map((o) => `${o.original} → ${o.suggested}`).join('; ')])} />
        <h4>Vocabulary</h4>
        <Metrics values={Object.fromEntries(Object.entries(grammar.vocabulary ?? {}).filter(([, v]) => v && 'value' in v))} />
        <Raw title="Everything in this module" value={grammar} />
      </>
    ),
    () => (
      <>
        <h4>The inputs every formula uses</h4>
        <Table head={['Symbol', 'Value']} rows={Object.entries(math.inputs ?? {})} />
        <Timeline timeline={math.timeline} />
        <Metrics values={math.metrics} />
        <Raw title="Pauses" value={math.pauses} />
      </>
    ),
    () => (
      <>
        <Metrics values={mix.metrics} />
        <p>{mix.counting_rule}</p>
        <Table head={['Word', 'Language', 'Class', 'Uncertain']} rows={result.tokens.map((t) => [t.text, t.lang, t.pos, t.uncertain])} />
        <Raw title="Learning opportunities (hypotheses)" value={mix.learning_opportunities} />
      </>
    ),
    () => (
      <>
        <Metrics values={Object.fromEntries(Object.entries(result.semantic_analysis).filter(([k]) => k !== 'strengths'))} />
        <Table head={['Topic', 'Said', 'Meaning', 'Language', 'Complete', 'Clear', 'Uncertain']}
          rows={result.thought_map.map((t) => [t.topic, t.original, t.meaning, t.language, t.complete, t.clear, t.uncertain])} />
        <Raw title="Strengths" value={result.communication_strengths} />
      </>
    ),
    () => (
      <>
        <Table head={['Signal', 'Evidence', 'Count', 'Source', 'Reliability', 'Other explanations']}
          rows={(result.behavioural_observations.observations ?? []).map((o) => [o.signal, o.evidence, o.count, o.source, o.reliability,
            o.alternative_explanations.join(', ')])} />
        <Raw title="Not observed or unavailable" value={result.behavioural_observations.not_observed_or_unavailable} />
      </>
    ),
    () => (
      <>
        <p>Attempt {progress.attempt_number}</p>
        <Metrics values={Object.fromEntries(Object.entries(progress).filter(([k]) => k !== 'attempt_number'))} />
        <Raw title="Everything in this module" value={progress} />
      </>
    ),
    () => (
      <>
        <h4>Recommended next opportunity</h4>
        <p>{result.recommended_learning_opportunity?.label ?? 'none'} {show(result.recommended_learning_opportunity?.why ?? '')}</p>
        <h4>Support indices (heuristic, internal only)</h4>
        <Table head={['Index', 'Value', 'Worked out with your numbers', 'Missing', 'Note']}
          rows={Object.entries(result.learner_support_indices).map(([k, v]) => [k, v.value, v.working ?? '',
            v.missing_features.join(', '), v.reason ?? ''])} />
        <h4>Feature vector</h4>
        <Table head={['Feature', 'Raw', 'Normalised', 'Worked out', 'Unit', 'Source']}
          rows={Object.entries(result.feature_vector).map(([k, v]) => [k, v.raw, v.normalised, v.working ?? '', v.unit, v.source])} />
        <h4>Proportions and Bayesian estimates</h4>
        <Table head={['Event', 'k', 'n', 'Observed', 'Posterior mean', 'Worked out', '95% interval', 'Caveat']}
          rows={Object.entries(result.bayesian_estimates).filter(([k]) => k !== 'F_recurring_grammar')
            .concat(Object.entries(result.bayesian_estimates.F_recurring_grammar ?? {}))
            .map(([k, v]) => [k, v.k, v.n, v.raw, v.mean, v.working ?? '', v.credible_interval_95?.map((n) => n.toFixed(2)).join(' to '), v.caveat])} />
        <details>
          <summary>How was this calculated?</summary>
          <p>Normalised = clip((raw − lower) ÷ (upper − lower), 0, 1), bounds in backend/config/normalisation.json.</p>
          <p>Posterior mean = (k + α) ÷ (n + α + β), prior Beta(α, β) in thresholds.json.</p>
          <p>Index = Σ(weight × value) ÷ Σ(weight), over available features only; needs the minimum coverage. Weights in pattern_weights.json.</p>
          <pre>{JSON.stringify({ indices: result.learner_support_indices, proportions: result.conditional_proportions }, null, 2)}</pre>
        </details>
      </>
    ),
    () => <Progress progress={result.progress_comparison} />,
    () => (
      <>
        <p>Chosen: {result.practice_selection?.chosen ?? 'none'}</p>
        <Table head={['Issue', 'Numbers that triggered it']} rows={Object.entries(result.practice_selection?.detected ?? {})} />
        <Table head={['Tried in order', 'Evidence', 'Had material']} rows={(result.practice_selection?.tried ?? []).map((t) => [t.kind, t.evidence, t.offered])} />
        <Raw title="Practice card" value={result.feedback.practice} />
        <Raw title="Voice segments (English and Hindi)" value={result.feedback.segments} />
      </>
    ),
    () => (
      <>
        <p>Level: {result.games?.level} (beginner unless independent_practice_readiness is known and high). Offered now: {result.games?.invitation?.game ?? 'none'}</p>
        <h4>Chosen (up to 3; rank = 3 × affects_communication + min(count, 3) + seen_before)</h4>
        <Table head={['Game', 'Rank', 'Worked out', 'Evidence']}
          rows={(result.games?.all ?? []).map((g) => [g.game, g.rank, g.rank_working, g.evidence])} />
        <h4>Skipped as uncertain</h4>
        <Table head={['Game', 'Reason']} rows={(result.games?.skipped ?? []).map((s) => [s.game, s.reason])} />
        <h4>Pending games from earlier attempts</h4>
        <Table head={['Game', 'What happened']} rows={(result.games?.plan ?? []).map((p) => [p.game, p.action])} />
        <p>Fillers: transcript {result.mathematical_speech_analysis?.metrics?.filled_pauses?.value ?? '—'},
          in context {result.mathematical_speech_analysis?.metrics?.context_fillers?.working ?? '—'},
          verbatim pass {result.mathematical_speech_analysis?.metrics?.filler_evidence_verbatim?.value ?? result.mathematical_speech_analysis?.metrics?.filler_evidence_verbatim?.reason ?? '—'}</p>
      </>
    ),
    () => <Saved attemptId={result.attempt_id} />,
  ];

  return (
    <section className="debug dash" aria-label="Analysis dashboard">
      <h2>Analysis</h2>
      <div className="dash-tabs" role="tablist">
        {TABS.map((name, i) => (
          <button key={name} type="button" role="tab" aria-selected={tab === i} className="secondary" onClick={() => setTab(i)}>{name}</button>
        ))}
      </div>
      <div role="tabpanel">{panels[tab]()}</div>
      <Raw title={`Model runs (used: ${result.llm.provider ?? 'none'})`} value={result.llm.runs} />
      <Raw title={`Guard log (${result.guard_log.length})`} value={result.guard_log} />
      <Raw title="Time per module (ms), errors and limits" value={{ times: result.processing_times, errors: result.module_errors, limits: result.limitations }} />
    </section>
  );
}
