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
