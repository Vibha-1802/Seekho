// Calls for feedback, events and deletion. Each browser gets a random learner id.
import { sessionId } from './transcription/api.js';

function learnerId() {
  const fresh = () => globalThis.crypto?.randomUUID?.() ?? `l-${Date.now()}`;
  try {
    const saved = localStorage.getItem('didi-learner') ?? fresh();
    localStorage.setItem('didi-learner', saved);
    return saved;
  } catch {
    return sessionId;
  }
}

async function call(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { 'X-Session-Id': sessionId, 'X-Learner-Id': learnerId(), 'Content-Type': 'application/json' },
    signal: AbortSignal.timeout(150_000),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response;
}

export const analyseAttempt = async (body) => (await call('/api/analyse', { method: 'POST', body: JSON.stringify(body) })).json();

export const logEvent = (type, attemptId, extra = {}) =>
  call('/api/interaction-events', { method: 'POST', body: JSON.stringify({ type, attempt_id: attemptId, ...extra }) }).catch(() => {});

export const getAttempt = async (attemptId) => (await call(`/api/attempts/${attemptId}`)).json();

export const deleteAttempt = (attemptId) => call(`/api/attempts/${attemptId}`, { method: 'DELETE' }).catch(() => {});

export const deleteEverything = () => call('/api/learner', { method: 'DELETE' });

export const fetchSpeech = async (body) => (await call('/api/tts', { method: 'POST', body: JSON.stringify(body) })).blob();
