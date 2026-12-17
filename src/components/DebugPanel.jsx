// Developer panel, shown only with ?debug=1.
import { runMetrics } from '../metrics/index.js';
import { MODES } from '../services/transcription/settings.js';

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
      <h3>Structured transcript</h3>
      <pre>{JSON.stringify(transcripts.map((t) => ({ ...t, metrics: runMetrics(t) })), null, 2)}</pre>
    </aside>
  );
}
