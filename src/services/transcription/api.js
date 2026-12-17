export async function getAvailability() {
  try {
    const response = await fetch('/health', { signal: AbortSignal.timeout(4000) });
    return response.ok ? await response.json() : { sarvam: false, whisper: false, offline: true };
  } catch {
    return { sarvam: false, whisper: false, offline: true };
  }
}

export async function postAudio(provider, wav) {
  const response = await fetch(`/transcribe?provider=${provider}`, {
    method: 'POST',
    headers: { 'Content-Type': 'audio/wav' },
    body: wav,
    signal: AbortSignal.timeout(25_000),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.error ?? `HTTP ${response.status}`);
  }
  return response.json();
}

// Random per tab, so cached results are never shared between people.
// Kept for this tab across reloads (sessionStorage), so "Maybe later" lasts the whole session.
export const sessionId = (() => {
  const fresh = globalThis.crypto?.randomUUID?.() ?? `s-${Date.now()}`;
  try {
    const saved = sessionStorage.getItem('didi-session') ?? fresh;
    sessionStorage.setItem('didi-session', saved);
    return saved;
  } catch {
    return fresh;
  }
})();

export async function postReconcile(wav) {
  const response = await fetch('/reconcile', {
    method: 'POST',
    headers: { 'Content-Type': 'audio/wav', 'X-Session-Id': sessionId },
    body: wav,
    signal: AbortSignal.timeout(150_000),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export const forgetRecording = () =>
  fetch('/reconcile', { method: 'DELETE', headers: { 'X-Session-Id': sessionId } }).catch(() => {});
