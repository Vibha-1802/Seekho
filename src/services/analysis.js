// Calls for feedback, events and deletion. Each browser gets a random learner id.
import { sessionId } from './transcription/api.js';

export function learnerId() {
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

// ---- games
const contentCache = new Map();

/** Content for one offered game. Started as soon as feedback arrives, then reused. */
export function loadGame(gameId) {
  if (!contentCache.has(gameId)) {
    const promise = call('/api/games', { method: 'POST', body: JSON.stringify({ game_id: gameId }) }).then((r) => r.json());
    promise.catch(() => contentCache.delete(gameId));
    contentCache.set(gameId, promise);
  }
  return contentCache.get(gameId);
}

export const nextGame = async (attempt) => (await call(`/api/games/next${attempt ? `?attempt=${encodeURIComponent(attempt)}` : ''}`)).json();

export const setGameStatus = (gameId, status) =>
  call(`/api/games/${gameId}/status`, { method: 'POST', body: JSON.stringify({ status }) }).catch(() => {});

export async function checkRound(gameId, round, step, wav) {
  const query = new URLSearchParams({ game_id: gameId, round: String(round), step: step ?? '' });
  const response = await fetch(`/api/games/check?${query}`, {
    method: 'POST',
    headers: { 'X-Session-Id': sessionId, 'X-Learner-Id': learnerId(), 'Content-Type': 'audio/wav' },
    body: wav,
    signal: AbortSignal.timeout(40_000),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
