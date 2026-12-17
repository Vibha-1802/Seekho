// Small helpers for the 16kHz mono PCM16 WAV the app records.
const HEADER = 44;
const BYTES_PER_MS = 32;
const LOUD = 500; // same level the browser uses to call a chunk silent

export const durationMs = (wav) => Math.max(0, Math.round((wav.length - HEADER) / BYTES_PER_MS));

/** true / false, or null when the interval is unknown. */
export function hasSound(wav, startMs, endMs) {
  if (startMs == null || endMs == null) return null;
  const from = HEADER + Math.max(0, Math.floor(startMs)) * BYTES_PER_MS;
  const to = Math.min(wav.length - 1, HEADER + Math.ceil(endMs) * BYTES_PER_MS);
  for (let i = from; i < to; i += 2) if (Math.abs(wav.readInt16LE(i)) > LOUD) return true;
  return false;
}

export const isSilent = (wav) => hasSound(wav, 0, durationMs(wav)) === false;

export function slice(wav, startMs, endMs) {
  const data = wav.subarray(HEADER + Math.floor(startMs) * BYTES_PER_MS, HEADER + Math.floor(endMs) * BYTES_PER_MS);
  const out = Buffer.concat([wav.subarray(0, HEADER), data]);
  out.writeUInt32LE(36 + data.length, 4);
  out.writeUInt32LE(data.length, 40);
  return out;
}
