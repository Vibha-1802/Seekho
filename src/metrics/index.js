/**
 * Metrics over a structured transcript. None are registered yet.
 *
 *   registerMetric('name', (transcript) => value)
 *   runMetrics(transcript) // { name: value }
 *
 * Ideas for later:
 *   - pause count and pause duration (gaps between word timestamps)
 *   - number of Hindi switches and total Hindi duration
 *   - filler words (um, matlab, actually) - needs Sarvam's "verbatim" mode
 *   - speaking pace (words per minute)
 *
 * Note: Sarvam's live stream gives times per segment, not per word. For pauses,
 * re-send the full recording to POST /transcribe, which returns word times.
 */
const registry = new Map();

export function registerMetric(name, fn) {
  registry.set(name, fn);
}

export function runMetrics(transcript) {
  return Object.fromEntries([...registry].map(([name, fn]) => [name, fn(transcript)]));
}
