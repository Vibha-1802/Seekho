// Developer panel, shown only with ?debug=1.
import { runMetrics } from '../metrics/index.js';
import { MODES } from '../services/transcription/settings.js';

function Comparison({ result }) {
  const { providers } = result.transcription_metadata;
  const disputed = result.aligned_tokens.filter((t) => t.status !== 'agreed' && t.status !== 'single_source');
  const lines = [
    `Sarvam (${providers.sarvam.status}, ${providers.sarvam.processingMs ?? '-'}ms): ${result.raw_sarvam_transcript ?? '-'}`,
    `Whisper (${providers.whisper.status}, ${providers.whisper.processingMs ?? '-'}ms): ${result.raw_whisper_transcript ?? '-'}`,
    `Reconciled: ${result.reconciled_transcript}`,
    `Agreement: ${JSON.stringify(result.agreement_statistics)}`,
    ...disputed.map((t) => `${t.sarvam ?? '∅'} | ${t.whisper ?? '∅'} → ${t.selected || '∅'} [${t.status}: ${t.types.join(', ')}] ${t.reason}`),
  ];
  return (
    <>
      <h3>Comparison</h3>
      <pre>{lines.join('\n')}</pre>
    </>
  );
}

export default function DebugPanel({ mode, onMode, locked, available, transcripts, logs }) {
  return (
    <aside className="debug" aria-label="Developer panel">
      <label>
        Provider{' '}
        <select value={mode} disabled={locked} onChange={(e) => onMode(e.target.value)}>
          {MODES.map((m) => <option key={m} value={m}>{m === 'compare' ? 'Compare both' : m}</option>)}
        </select>
      </label>
      <p>Keys on server: {available ? `sarvam ${available.sarvam ? 'yes' : 'no'}, whisper ${available.whisper ? 'yes' : 'no'}${available.offline ? ' (server not reachable)' : ''}` : 'checking'}</p>
      <h3>Timings</h3>
      <pre>{logs.join('\n') || 'Nothing yet'}</pre>
      {transcripts.filter((t) => t.result).map((t) => <Comparison key={t.recordingId} result={t.result} />)}
      <h3>Structured transcript</h3>
      <pre>{JSON.stringify(transcripts.map((t) => ({ ...t, metrics: runMetrics(t) })), null, 2)}</pre>
    </aside>
  );
}
