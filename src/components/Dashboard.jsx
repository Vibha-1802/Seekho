// Developer view (?debug=1). Learners never see this.
import { useEffect, useState } from 'react';
import { getAttempt } from '../services/analysis.js';

const TABS = ['Grammar', 'Math and speech', 'Hindi-English', 'Meaning', 'Behaviour', 'Progression', 'Patterns', 'Saved'];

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

const Metrics = ({ values }) => (
  <Table
    head={['Name', 'Value', 'Unit', 'Status', 'From', 'How']}
    rows={Object.entries(values ?? {}).map(([name, m]) => [name, m?.value, m?.unit ?? '', m?.reason ?? m?.status ?? '', m?.source ?? '',
      m?.denominator !== undefined ? `${m.method ?? ''} (${m.numerator}/${m.denominator})` : m?.method ?? ''])}
  />
);

const Raw = ({ title, value }) => (
  <details><summary>{title}</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>
);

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
        <Table head={['Index', 'Value', 'Coverage', 'Contributions', 'Missing', 'Note']}
          rows={Object.entries(result.learner_support_indices).map(([k, v]) => [k, v.value, v.coverage, v.weighted_contributions,
            v.missing_features.join(', '), v.reason ?? ''])} />
        <h4>Feature vector</h4>
        <Table head={['Feature', 'Raw', 'Normalised', 'Unit', 'Source']}
          rows={Object.entries(result.feature_vector).map(([k, v]) => [k, v.raw, v.normalised, v.unit, v.source])} />
        <h4>Proportions and Bayesian estimates</h4>
        <Table head={['Event', 'k', 'n', 'Observed', 'Posterior mean', '95% interval', 'Caveat']}
          rows={Object.entries(result.bayesian_estimates).filter(([k]) => k !== 'F_recurring_grammar')
            .concat(Object.entries(result.bayesian_estimates.F_recurring_grammar ?? {}))
            .map(([k, v]) => [k, v.k, v.n, v.raw, v.mean, v.credible_interval_95?.map((n) => n.toFixed(2)).join(' to '), v.caveat])} />
        <details>
          <summary>How was this calculated?</summary>
          <p>Normalised = clip((raw − lower) ÷ (upper − lower), 0, 1), bounds in backend/config/normalisation.json.</p>
          <p>Posterior mean = (k + α) ÷ (n + α + β), prior Beta(α, β) in thresholds.json.</p>
          <p>Index = Σ(weight × value) ÷ Σ(weight), over available features only; needs the minimum coverage. Weights in pattern_weights.json.</p>
          <pre>{JSON.stringify({ indices: result.learner_support_indices, proportions: result.conditional_proportions }, null, 2)}</pre>
        </details>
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
